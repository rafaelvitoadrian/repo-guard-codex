"""Pembatasan per permintaan, termasuk percobaan cadangan dan putaran lanjutan."""

import http.client
import json
import math
import subprocess
import time
from copy import copy
from threading import Lock

# Daftar konservatif untuk Priority Processing pada Chat Completions.
PRIORITY = {"openai": ("gpt-4.1", "gpt-4.1-mini")}
TEMPORARY = {503, 529}


class Rejected(ValueError):
    """Hanya kategori dari status HTTP yang boleh masuk jurnal."""

    def __init__(self, status):
        self.category = {
            401: "auth",
            403: "access",
            429: "quota",
            451: "access",
        }.get(status, "temporary" if status in TEMPORARY else "request")
        super().__init__("Permintaan ditolak penyedia")


def routes(args):
    """Setiap pasangan disetujui eksplisit, tanpa mengubah tujuan data."""
    from .capabilities import reported_model

    backups = getattr(args, "fallback", [])
    models = [args.model]
    if backups:
        if (
            args.provider not in ("openai", "anthropic")
            or len(backups) > 2
            or not args.budget
            or getattr(args, "sealed", False)
            or getattr(args, "sealed_child", False)
        ):
            raise ValueError(
                "Cadangan perlu OpenAI atau Anthropic, --budget, maksimal dua model dan tanpa --sealed"
            )
        for route in backups:
            provider, _, model = route.partition(":")
            if (
                provider != args.provider
                or model in models
                or not reported_model(model)
                or ":" in model
                or "/" in model
                or len(model) > 120
            ):
                raise ValueError("Gunakan PENYEDIA:MODEL unik dari penyedia utama")
            models.append(model)
    fast = getattr(args, "fast", False)
    if fast and (
        getattr(args, "reasoning", None)
        or any(m not in PRIORITY.get(args.provider, ()) for m in models)
    ):
        raise ValueError("Mode cepat tidak tersedia untuk kombinasi ini")
    cap = getattr(args, "budget_usd", None)
    if cap is not None and (not math.isfinite(cap) or not 0 < cap <= 1e6):
        raise ValueError("Batas USD harus positif dan hingga satu juta")
    if (cap is not None or fast) and (not args.input_rate or not args.output_rate):
        raise ValueError(
            "Tetapkan tarif maksimum positif --input-rate dan --output-rate termasuk premi"
        )
    return models


def total(records, field):
    values = [
        r.get(field)
        for r in records
        if not r.get("reused") and r.get("state") != "cancelled"
    ]
    return math.fsum(values) if values and None not in values else None


def expense(args, usage):
    if getattr(args, "input_rate", None) is None or not usage:
        return None
    if "input_tokens" not in usage or "output_tokens" not in usage:
        return None
    # Cache merupakan bagian input. Tarif maksimum juga berlaku pada cache.
    return (
        args.input_rate * usage["input_tokens"]
        + args.output_rate * usage["output_tokens"]
    ) / 1e6


class Admission:
    """Satu buku reservasi bersama untuk antrean paralel, tidak ikut diekspor."""

    def __init__(self, args, run):
        from .broker import token_count

        self.lock = Lock()
        self.control = None
        self.stopped = None
        self.tokens = 0
        self.usd = 0
        self.limit = getattr(args, "budget_usd", None)
        self.budget = args.budget
        history = [
            v
            for p in run.get("panels", [])
            for v in p["votes"]
            if not v.get("reused") and v.get("state") != "cancelled"
        ]
        history += [a for a in run.get("attempts", []) if a["source"] == "model"]
        history += run.get("privacy_checks", [])
        for v in history:
            tokens = token_count(v)
            cost = v.get("actual_usd")
            if cost is None:
                cost = v.get("estimated_usd")
            if self.limit is not None and cost is None:
                raise ValueError("Biaya sesi sebelumnya tidak tersedia")
            self.tokens += (tokens or 0) + v.get("unconfirmed_reservation", 0)
            self.usd += (cost or 0) + v.get("unconfirmed_usd", 0)

    def take(self, tokens, usd):
        with self.lock:
            if self.stopped:
                return self.stopped
            if (self.budget is not None and self.tokens + tokens > self.budget) or (
                self.limit is not None and self.usd + usd > self.limit
            ):
                self.stopped = "budget"
                return self.stopped
            self.tokens += tokens
            self.usd += usd

    def settle(self, tokens, usd, stop=None):
        with self.lock:
            self.tokens += tokens
            self.usd += usd
            self.stopped = self.stopped or stop


def review(role, kind, data, args, notify):
    """Hanya satu suara per peran. Jangan pindah setelah kegagalan ambigu."""
    from . import broker, panel

    models = routes(args)
    ledger = args.admission
    deadline = time.monotonic() + args.timeout
    tokens = len(json.dumps(data).encode()) + 1024 + args.max_output
    usd = (
        expense(
            args,
            {
                "input_tokens": tokens - args.max_output,
                "output_tokens": args.max_output,
            },
        )
        or 0
    )
    attempts = []
    held = 0
    for i, model in enumerate(models):
        current = copy(args)
        current.model = model
        while (
            ledger.control and ledger.control.exists() and time.monotonic() < deadline
        ):
            action = ledger.control.read_text().strip()
            if action == "pause":
                time.sleep(0.1)
                continue
            if action != "resume":
                ledger.settle(0, 0, "cancelled")
            break
        current.timeout = math.ceil(deadline - time.monotonic())
        reason = "timeout" if current.timeout <= 0 else ledger.take(tokens, usd)
        if reason:
            break
        started = time.monotonic()
        record = {"model": model, "provider": args.provider, "actor": role}
        attempts.append(record)
        try:
            vote = panel.worker(role, kind, data, current, notify)
        except broker.Rejected as exc:
            reason = exc.category
            record.update(result=reason, usage=None)
            held += 1
            if reason == "temporary" and i + 1 < len(models):
                notify("fallback")
                continue
            break
        except (
            OSError,
            ValueError,
            KeyError,
            IndexError,
            TypeError,
            AttributeError,
            RecursionError,
            http.client.HTTPException,
            subprocess.SubprocessError,
        ):
            # Hentikan antrean tanpa mengutip pesan atau badan respons penyedia.
            reason = "request"
            record.update(result=reason, usage=None)
            held += 1
            break
        finally:
            record["duration_seconds"] = round(time.monotonic() - started, 3)
        estimate = expense(args, vote.get("usage"))
        actual = vote.get("actual_usd")
        measured = broker.token_count(vote)
        record.update(
            result=vote.get("provider_error", vote["state"]),
            usage=vote.get("usage"),
            session=vote.get("session"),
            reported_model=vote.get("reported_model"),
            actual_mode=vote.get("actual_mode"),
            actual_usd=actual,
            estimated_usd=estimate,
        )
        ledger.settle(
            measured - tokens if measured is not None else 0,
            (actual if actual is not None else estimate or usd) - usd,
            vote.get("provider_error")
            or (
                "budget"
                if measured is None and (ledger.budget or ledger.limit)
                else None
            ),
        )
        break
    if reason:
        ledger.settle(0, 0, reason)
        vote = {
            "actor": role,
            "state": "failed",
            "provider_error": reason,
            "verdict": "needs-review",
            "evidence": "Pengiriman dihentikan",
            "usage": None,
        }
        if not attempts:
            vote.update(
                state="cancelled", usage={"input_tokens": 0, "output_tokens": 0}
            )
    vote.update(requests=attempts, unconfirmed_reservation=held * tokens)
    if held and usd:
        vote["unconfirmed_usd"] = held * usd
    if held:
        vote["actual_usd"] = None
    return vote
