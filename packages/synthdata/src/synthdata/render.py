from importlib.resources import files

from jinja2 import Environment, PackageLoader, select_autoescape

from claims_core.domain.enums import DocType
from synthdata.truth import TruthClaim

_env = Environment(
    loader=PackageLoader("synthdata", "templates"),
    autoescape=select_autoescape(enabled_extensions=("html", "j2")),
)
_env.filters["us_date"] = lambda d: d.strftime("%m/%d/%Y")
_env.filters["money"] = lambda v: f"${v:,.2f}"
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


def render_packet(truth: TruthClaim) -> dict[DocType, bytes]:
    inv = truth.plumber_invoice
    labor = round(inv.total_amount * 0.6, 2)
    html = {
        DocType.FNOL: _env.get_template("fnol.html.j2").render(
            css=_CSS, claim_id=truth.claim_id, f=truth.fnol, cat_event_code=truth.cat_event_code
        ),
        DocType.DECLARATIONS: _env.get_template("declarations.html.j2").render(
            css=_CSS, d=truth.declarations
        ),
        DocType.PLUMBER_INVOICE: _env.get_template("plumber_invoice.html.j2").render(
            css=_CSS,
            p=inv,
            customer_name=truth.policy.insured_name,
            address=truth.policy.property_address,
            narrative=truth.plumber_narrative,
            duration_text=_duration_text(inv.leak_duration_days),
            line_items=[
                ("Labor", labor),
                ("Materials and parts", round(inv.total_amount - labor, 2)),
            ],
        ),
    }
    return {doc_type: _html_to_pdf(page) for doc_type, page in html.items()}
