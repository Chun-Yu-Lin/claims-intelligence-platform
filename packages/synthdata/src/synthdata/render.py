"""Render each claim document to PDF from the truth, honouring its style and missing field."""

from importlib.resources import files

from jinja2 import Environment, PackageLoader, select_autoescape

from synthdata.formats import format_date, format_money, format_policy
from synthdata.narratives import SLOTS
from synthdata.photos import PhotoLibrary
from synthdata.truth import CLEAN_STYLE, TEXT_DOC_KEYS, TruthClaim

_env = Environment(
    loader=PackageLoader("synthdata", "templates"),
    autoescape=select_autoescape(enabled_extensions=("html", "j2")),
)
_env.filters["date"] = lambda d, s: format_date(d, s.date_style)
_env.filters["money"] = lambda v, s: format_money(v, s.amount_style)
_env.filters["policy"] = lambda p, s: format_policy(p, s.policy_style)
_CSS = files("synthdata").joinpath("templates/base.css").read_text("utf-8")


def _html_to_pdf(html: str) -> bytes:
    from weasyprint import HTML  # imported lazily: needs the pango system library

    return HTML(string=html).write_pdf()


def _duration_text(days: int | None) -> str:
    if days is None:
        return "N/A (no plumbing leak found)"
    if days == 0:
        return "Less than 1 day"
    return f"Approximately {days} days"


def render_document(truth: TruthClaim, key: str) -> bytes:
    if key in SLOTS and key not in truth.narratives:
        raise ValueError(f"{truth.claim_id}: call attach_narratives before rendering {key}")
    mess = truth.doc_mess(key)
    view = truth.canonical(key)
    if mess.missing_field is not None:
        current = getattr(view, mess.missing_field)
        view = view.model_copy(
            update={mess.missing_field: [] if isinstance(current, list) else None}
        )
    context = {
        "css": _CSS,
        "t": truth,
        "d": view,
        "s": mess.format_style or CLEAN_STYLE,
        "narrative": truth.narratives.get(key, ""),
    }
    if key == "plumber_invoice":
        labor = round(view.total_amount * 0.6, 2)
        context["line_items"] = [
            ("Labor", labor),
            ("Materials and parts", round(view.total_amount - labor, 2)),
        ]
        context["duration_text"] = _duration_text(view.leak_duration_days)
    return _html_to_pdf(_env.get_template(f"{key}.html.j2").render(**context))


def render_packet(truth: TruthClaim, photos: PhotoLibrary) -> dict[str, bytes]:
    packet = {key: render_document(truth, key) for key in TEXT_DOC_KEYS}
    for i, photo in enumerate(truth.photos, start=1):
        packet[f"photo_{i}"] = photos.get(photo.library_id)
    return packet
