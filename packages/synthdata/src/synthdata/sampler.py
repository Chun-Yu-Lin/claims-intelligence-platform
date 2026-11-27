import random
from datetime import date, timedelta
from decimal import Decimal

from faker import Faker

from claims_core.domain.enums import CoveragePosition, Route
from claims_core.domain.models import Policy
from claims_core.trust.schemas import (
    DeclarationsExtraction,
    FnolExtraction,
    PlumberInvoiceExtraction,
)
from synthdata.truth import Scenario, TruthClaim

FAST_TRACK_MAX_AMOUNT = 10_000.0  # keep equal to the gateway's GATE_MAX_AMOUNT default
CAT_EVENT_CODE = "FREEZE-2026-02"
LOSS_WINDOW_START = date(2026, 2, 14)
ROOMS = ["kitchen", "main bathroom", "laundry room", "basement", "hallway", "primary bedroom"]
VENDORS = [
    "Hill Country Plumbing",
    "Lone Oak Plumbing & Drain",
    "Capitol Rooter Co.",
    "Bluebonnet Pipe Works",
]


def _scenario_plan(n: int, rng: random.Random) -> list[Scenario]:
    burst = round(n * 0.5)
    seepage = round(n * 0.25)
    plan = (
        [Scenario.BURST_PIPE] * burst
        + [Scenario.LONG_TERM_SEEPAGE] * seepage
        + [Scenario.EXTERNAL_FLOOD] * (n - burst - seepage)
    )
    rng.shuffle(plan)
    return plan


def _make_claim(index: int, scenario: Scenario, rng: random.Random, fake: Faker) -> TruthClaim:
    claim_id = f"CLM-{index:05d}"
    policy_number = f"HO3-{rng.randint(1_000_000, 9_999_999)}"
    insured = fake.name()
    address = f"{fake.street_address()}, {fake.city()}, TX {fake.zipcode_in_state('TX')}"
    loss = LOSS_WINDOW_START + timedelta(days=rng.randint(0, 4))
    reported = loss + timedelta(days=rng.randint(0, 3))
    term_start = loss - timedelta(days=rng.randint(30, 330))
    term_end = term_start + timedelta(days=365)
    cov_a = float(rng.randrange(180_000, 650_000, 5_000))
    deductible = float(rng.choice([500, 1000, 2500]))
    service_date = loss + timedelta(days=rng.randint(0, 2))
    rooms = rng.sample(ROOMS, k=rng.randint(1, 2))
    room = rooms[0]

    if scenario == Scenario.BURST_PIPE:
        cause, duration = "sudden_discharge", 0
        total = round(rng.uniform(400, 14_000), 2)
        narrative = (
            f"Emergency call-out. Found a burst 1/2 in. copper supply line inside the {room} "
            "wall; the pipe split from freezing during the hard freeze. Leak began on "
            f"{loss:%m/%d/%Y} and was stopped the same day. Replaced 4 ft of line and "
            "pressure-tested the system."
        )
        description = f"A pipe burst in the {room} during the freeze and water spread fast."
        coverage = CoveragePosition.COVERED
        clauses: tuple[str, ...] = ("SEC1-COV-A", "SEC1-PERIL-ACCIDENTAL-DISCHARGE")
        route = Route.FAST_TRACK if total <= FAST_TRACK_MAX_AMOUNT else Route.DESK
    elif scenario == Scenario.LONG_TERM_SEEPAGE:
        cause, duration = "gradual_seepage", rng.randint(30, 120)
        total = round(rng.uniform(350, 3_500), 2)
        narrative = (
            f"Located a slow leak at a corroded fitting under the {room} sink. Staining, rot "
            f"and mold on the subfloor indicate leakage over approximately {duration} days. "
            "Replaced the fitting and a section of drain line."
        )
        description = f"Noticed a warped floor and musty smell in the {room}; water under cabinet."
        coverage = CoveragePosition.NOT_COVERED
        clauses = ("SEC1-EXCL-SEEPAGE",)
        route = Route.DESK
    else:
        cause, duration = "external_flood", None
        total = round(rng.uniform(250, 900), 2)
        narrative = (
            "Inspection only. Pressure-tested supply and drain lines: no plumbing failure "
            "found. Water entry is from outside: snowmelt runoff overflowed the nearby creek "
            f"and entered the {room} at ground level. No plumbing repair required."
        )
        description = f"Water came into the {room} from outside after the snow melted."
        coverage = CoveragePosition.NOT_COVERED
        clauses = ("SEC1-EXCL-WATER",)
        route = Route.DESK

    policy = Policy(
        policy_number=policy_number,
        insured_name=insured,
        property_address=address,
        term_start=term_start,
        term_end=term_end,
        coverage_a_limit=Decimal(str(cov_a)),
        deductible=Decimal(str(deductible)),
    )
    return TruthClaim(
        claim_id=claim_id,
        scenario=scenario,
        cat_event_code=CAT_EVENT_CODE,
        policy=policy,
        fnol=FnolExtraction(
            policy_number=policy_number,
            insured_name=insured,
            property_address=address,
            date_of_loss=loss,
            reported_date=reported,
            loss_description=description,
            affected_rooms=rooms,
        ),
        declarations=DeclarationsExtraction(
            policy_number=policy_number,
            insured_name=insured,
            property_address=address,
            term_start=term_start,
            term_end=term_end,
            coverage_a_limit=cov_a,
            deductible=deductible,
            endorsements=[],
        ),
        plumber_invoice=PlumberInvoiceExtraction(
            invoice_number=f"INV-{rng.randint(10_000, 99_999)}",
            vendor_name=rng.choice(VENDORS),
            service_date=service_date,
            cause_category=cause,
            leak_duration_days=duration,
            total_amount=total,
        ),
        plumber_narrative=narrative,
        gold_route=route,
        gold_coverage=coverage,
        gold_clauses=clauses,
    )


def generate_claims(n: int, seed: int) -> list[TruthClaim]:
    rng = random.Random(seed)
    fake = Faker("en_US")
    fake.seed_instance(seed)
    return [
        _make_claim(i, scenario, rng, fake)
        for i, scenario in enumerate(_scenario_plan(n, rng), start=1)
    ]
