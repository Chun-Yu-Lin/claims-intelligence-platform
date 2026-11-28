"""Truth-first sampler: the correct answer for every claim is drawn before any document exists."""

import random
from datetime import date, timedelta
from decimal import Decimal

from faker import Faker

from claims_core.domain.enums import CoveragePosition, Route
from claims_core.domain.models import Policy
from claims_core.trust.schemas import (
    AdjusterNotesExtraction,
    DeclarationsExtraction,
    FnolExtraction,
    LineItem,
    MitigationInvoiceExtraction,
    PhotoObservation,
    PlumberInvoiceExtraction,
    RepairEstimateExtraction,
)
from synthdata.truth import DocMess, FormatStyle, PhotoTruth, Scenario, TruthClaim
from synthdata.vocab import (
    BACKUP_ROOMS,
    FLOOD_ROOMS,
    PHOTO_VARIANTS,
    ROOMS,
    STANDING_WATER,
    library_id,
)

FAST_TRACK_MAX_AMOUNT = 10_000.0  # keep equal to the gateway's GATE_MAX_AMOUNT default
ESTIMATE_SUPPORT_RATIO_LIMIT = 2.0  # keep equal to checks.ESTIMATE_SUPPORT_RATIO
CAT_EVENT_CODE = "FREEZE-2026-02"
LOSS_WINDOW_START = date(2026, 2, 14)
TAX_RATE = 0.0825
WATER_BACKUP_ENDORSEMENT = "HO 04 95 Water Back-up and Sump Discharge or Overflow"
SUBLIMITS = (5_000.0, 10_000.0, 25_000.0)
OTHER_POLICIES_ENDORSED = 0.25

SCENARIO_COUNTS: dict[Scenario, int] = {  # per 100 claims; the spec's mix
    Scenario.BURST_PIPE: 30,
    Scenario.INFLATED_ESTIMATE: 14,
    Scenario.WATER_BACKUP_ENDORSED: 10,
    Scenario.WATER_BACKUP_UNENDORSED: 4,
    Scenario.LONG_TERM_SEEPAGE: 12,
    Scenario.EXTERNAL_FLOOD: 10,
    Scenario.WEAR_AND_TEAR: 10,
    Scenario.LAPSED_POLICY: 10,
}

MESSY_SHARE = 0.5
P_SCAN, P_FORMAT, P_MISSING = 0.3, 0.5, 0.2
MESSABLE_DOCS = (
    "fnol",
    "declarations",
    "plumber_invoice",
    "mitigation_invoice",
    "repair_estimate",
    "adjuster_notes",
)
OMITTABLE: dict[str, tuple[str, ...]] = {
    "fnol": ("date_of_loss", "reported_date"),
    "declarations": ("coverage_a_limit", "deductible"),
    "plumber_invoice": ("invoice_number", "service_date"),
    "mitigation_invoice": ("invoice_number", "start_date"),
    "repair_estimate": ("estimate_date", "tax"),
}

PLUMBERS = [
    "Hill Country Plumbing",
    "Lone Oak Plumbing & Drain",
    "Capitol Rooter Co.",
    "Bluebonnet Pipe Works",
]
MITIGATORS = [
    "Dry Creek Restoration",
    "Bluebonnet Water Removal",
    "Hill Country Drying Co.",
    "Pecan Street Restoration",
]
CONTRACTORS = ["Capitol Home Repair", "Live Oak Builders", "Prairie Restoration Contractors"]
ESTIMATE_ITEMS = (
    ("Remove and replace drywall", "SF"),
    ("Paint walls and ceiling", "SF"),
    ("Replace baseboard", "LF"),
    ("Replace flooring", "SF"),
    ("Debris removal and haul-off", "EA"),
)

_SUDDEN = (Scenario.BURST_PIPE, Scenario.INFLATED_ESTIMATE, Scenario.LAPSED_POLICY)
_BACKUP = (Scenario.WATER_BACKUP_ENDORSED, Scenario.WATER_BACKUP_UNENDORSED)
CAUSE: dict[Scenario, str] = {
    **{s: "sudden_discharge" for s in _SUDDEN},
    **{s: "sewer_backup" for s in _BACKUP},
    Scenario.LONG_TERM_SEEPAGE: "gradual_seepage",
    Scenario.EXTERNAL_FLOOD: "external_flood",
    Scenario.WEAR_AND_TEAR: "wear_and_tear",
}
FNOL_STORY: dict[str, str] = {
    "sudden_discharge": "A pipe burst in the {room} during the freeze and water spread fast.",
    "sewer_backup": "Dirty water came up through the floor drain in the {room}.",
    "gradual_seepage": "Noticed a warped floor and musty smell in the {room}; water under cabinet.",
    "external_flood": "Water came into the {room} from outside after the snow melted.",
    "wear_and_tear": "An old fitting gave way under the sink in the {room} and water leaked out.",
}


def scenario_counts(n: int) -> dict[Scenario, int]:
    """SCENARIO_COUNTS scaled to n claims (largest remainder, ties in declaration order)."""
    raw = {s: c * n / 100 for s, c in SCENARIO_COUNTS.items()}
    counts = {s: int(v) for s, v in raw.items()}
    leftover = n - sum(counts.values())
    for s in sorted(raw, key=lambda s: raw[s] - counts[s], reverse=True)[:leftover]:
        counts[s] += 1
    return counts


def _plan(n: int, rng: random.Random) -> list[tuple[Scenario, str]]:
    plan = []
    for scenario, count in scenario_counts(n).items():
        plan += [(scenario, "dev" if i % 2 == 0 else "test") for i in range(count)]
    rng.shuffle(plan)
    return plan


def _leak_days(scenario: Scenario, rng: random.Random) -> int | None:
    if scenario == Scenario.LONG_TERM_SEEPAGE:
        return rng.randint(30, 120)
    if scenario == Scenario.WEAR_AND_TEAR:
        return rng.randint(1, 10)
    if scenario == Scenario.EXTERNAL_FLOOD:
        return None
    return 0


def _rooms(scenario: Scenario, rng: random.Random) -> list[str]:
    pool = BACKUP_ROOMS if scenario in _BACKUP else ROOMS
    if scenario == Scenario.EXTERNAL_FLOOD:
        pool = FLOOD_ROOMS
    return rng.sample(pool, k=rng.randint(1, 2))


def _photo_damages(scenario: Scenario) -> tuple[str, ...]:
    if scenario in _SUDDEN:
        return ("water_stain", "standing_water")
    return {
        Scenario.WATER_BACKUP_ENDORSED: ("sewage",),
        Scenario.WATER_BACKUP_UNENDORSED: ("sewage",),
        Scenario.LONG_TERM_SEEPAGE: ("mold",),
        Scenario.EXTERNAL_FLOOD: ("standing_water",),
        Scenario.WEAR_AND_TEAR: ("water_stain",),
    }[scenario]


def _photos(scenario: Scenario, rooms: list[str], rng: random.Random) -> tuple[PhotoTruth, ...]:
    candidates = [
        (room, damage, variant)
        for room in rooms
        for damage in _photo_damages(scenario)
        for variant in range(1, PHOTO_VARIANTS + 1)
    ]
    picked = rng.sample(candidates, k=min(rng.randint(1, 3), len(candidates)))
    return tuple(
        PhotoTruth(
            library_id=library_id(room, damage, variant),
            observation=PhotoObservation(
                room=room, damage_type=damage, standing_water=STANDING_WATER[damage]
            ),
        )
        for room, damage, variant in picked
    )


def _mitigation_lines(rng: random.Random, days: int) -> tuple[tuple[str, float], ...]:
    return (
        ("Emergency service call", round(rng.uniform(150, 350), 2)),
        ("Water extraction", round(rng.uniform(400, 1800), 2)),
        (f"Dehumidifier rental ({days} days)", round(days * rng.uniform(70, 120), 2)),
        (f"Air movers ({days} days)", round(days * rng.uniform(90, 200), 2)),
        ("Antimicrobial treatment", round(rng.uniform(150, 600), 2)),
    )


def _estimate(rng: random.Random, target_subtotal: float, estimate_date: date):
    weights = [rng.uniform(0.5, 1.5) for _ in ESTIMATE_ITEMS]
    total_weight = sum(weights)
    items = []
    for (description, unit), weight in zip(ESTIMATE_ITEMS, weights, strict=True):
        quantity = 1.0 if unit == "EA" else float(rng.randint(40, 400))
        unit_price = round(target_subtotal * weight / total_weight / quantity, 2)
        items.append(
            LineItem(
                description=f"{description} ({unit})",
                quantity=quantity,
                unit_price=unit_price,
                amount=round(quantity * unit_price, 2),
            )
        )
    subtotal = round(sum(i.amount for i in items), 2)
    tax = round(subtotal * TAX_RATE, 2)
    return RepairEstimateExtraction(
        estimate_date=estimate_date,
        line_items=items,
        subtotal=subtotal,
        tax=tax,
        total_amount=round(subtotal + tax, 2),
    )


def _mess(rng: random.Random) -> dict[str, DocMess]:
    mess = {}
    for key in MESSABLE_DOCS:
        scan = rng.random() < P_SCAN
        style = None
        if rng.random() < P_FORMAT:
            style = FormatStyle(
                date_style=rng.choice(["iso", "long", "day_first"]),
                amount_style=rng.choice(["usd", "plain_usd"]),
                policy_style=rng.choice(["plain", "spaced"]),
            )
        missing = None
        if key in OMITTABLE and rng.random() < P_MISSING:
            missing = rng.choice(OMITTABLE[key])
        if scan or style is not None or missing is not None:
            mess[key] = DocMess(scan=scan, format_style=style, missing_field=missing)
    return mess


def _gold(scenario: Scenario, claimed: float, sublimit: float | None):
    covered_clauses = ("SEC1-COV-A", "SEC1-PERIL-ACCIDENTAL-DISCHARGE")
    fast = Route.FAST_TRACK if claimed <= FAST_TRACK_MAX_AMOUNT else Route.DESK
    match scenario:
        case Scenario.BURST_PIPE:
            return fast, CoveragePosition.COVERED, covered_clauses
        case Scenario.INFLATED_ESTIMATE:
            return Route.SIU, CoveragePosition.COVERED, covered_clauses
        case Scenario.WATER_BACKUP_ENDORSED:
            if claimed <= sublimit:
                return fast, CoveragePosition.COVERED, ("END-WATER-BACKUP",)
            return Route.DESK, CoveragePosition.PARTIAL, ("END-WATER-BACKUP",)
        case Scenario.WATER_BACKUP_UNENDORSED | Scenario.EXTERNAL_FLOOD:
            return Route.DESK, CoveragePosition.NOT_COVERED, ("SEC1-EXCL-WATER",)
        case Scenario.LONG_TERM_SEEPAGE:
            return Route.DESK, CoveragePosition.NOT_COVERED, ("SEC1-EXCL-SEEPAGE",)
        case Scenario.WEAR_AND_TEAR:
            return Route.DESK, CoveragePosition.NOT_COVERED, ("SEC1-EXCL-WEAR",)
        case Scenario.LAPSED_POLICY:
            return Route.DESK, CoveragePosition.NOT_COVERED, ("COND-POLICY-PERIOD",)
    raise AssertionError(scenario)


def _make_claim(index: int, scenario: Scenario, split: str, seed: int) -> TruthClaim:
    rng = random.Random(f"{seed}:{index}")
    fake = Faker("en_US")
    fake.seed_instance(seed * 1_000_003 + index)

    claim_id = f"CLM-{index:05d}"
    policy_number = f"HO3-{rng.randint(1_000_000, 9_999_999)}"
    insured = fake.name()
    address = f"{fake.street_address()}, {fake.city()}, TX {fake.zipcode_in_state('TX')}"

    loss = LOSS_WINDOW_START + timedelta(days=rng.randint(0, 4))
    reported = loss + timedelta(days=rng.randint(0, 3))
    if scenario == Scenario.LAPSED_POLICY:
        gap = timedelta(days=rng.randint(5, 60))
        if rng.random() < 0.5:  # expired before the loss
            term_end = loss - gap
            term_start = term_end - timedelta(days=365)
        else:  # starts after the loss
            term_start = loss + gap
            term_end = term_start + timedelta(days=365)
    else:
        term_start = loss - timedelta(days=rng.randint(30, 330))
        term_end = term_start + timedelta(days=365)

    if scenario == Scenario.WATER_BACKUP_ENDORSED or (
        scenario != Scenario.WATER_BACKUP_UNENDORSED and rng.random() < OTHER_POLICIES_ENDORSED
    ):
        sublimit: float | None = rng.choice(SUBLIMITS)
        endorsements = [WATER_BACKUP_ENDORSEMENT]
    else:
        sublimit, endorsements = None, []
    cov_a = float(rng.randrange(180_000, 650_000, 5_000))
    deductible = float(rng.choice([500, 1000, 2500]))

    cause = CAUSE[scenario]
    rooms = _rooms(scenario, rng)
    photos = _photos(scenario, rooms, rng)

    service_date = loss + timedelta(days=rng.randint(0, 2))
    plumber_total = round(
        rng.uniform(250, 600) if scenario == Scenario.EXTERNAL_FLOOD else rng.uniform(250, 1500), 2
    )
    drying_days = rng.randint(3, 6)
    start = loss + timedelta(days=rng.randint(0, 2))
    end = start + timedelta(days=drying_days)
    lines = _mitigation_lines(rng, drying_days)
    mitigation_total = round(sum(amount for _, amount in lines), 2)

    base = mitigation_total + plumber_total
    estimate_date = end + timedelta(days=rng.randint(1, 5))
    supported_total = rng.uniform(0.6, 1.5) * base
    if scenario == Scenario.INFLATED_ESTIMATE:
        printed_total = rng.uniform(2.6, 4.0) * base
    else:
        printed_total = supported_total
    estimate = _estimate(rng, printed_total / (1 + TAX_RATE), estimate_date)
    if scenario != Scenario.INFLATED_ESTIMATE:
        supported_total = estimate.total_amount

    inspection = reported + timedelta(days=rng.randint(1, 4))
    claimed = round(mitigation_total + plumber_total + estimate.total_amount, 2)
    route, coverage, clauses = _gold(scenario, claimed, sublimit)

    policy = Policy(
        policy_number=policy_number,
        insured_name=insured,
        property_address=address,
        term_start=term_start,
        term_end=term_end,
        coverage_a_limit=Decimal(str(cov_a)),
        deductible=Decimal(str(deductible)),
        endorsements=tuple(endorsements),
        water_backup_sublimit=Decimal(str(sublimit)) if sublimit else None,
    )
    messy = rng.random() < MESSY_SHARE
    return TruthClaim(
        claim_id=claim_id,
        scenario=scenario,
        split=split,
        cat_event_code=CAT_EVENT_CODE,
        policy=policy,
        fnol=FnolExtraction(
            policy_number=policy_number,
            insured_name=insured,
            property_address=address,
            date_of_loss=loss,
            reported_date=reported,
            loss_description=FNOL_STORY[cause].format(room=rooms[0]),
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
            endorsements=endorsements,
            water_backup_sublimit=sublimit,
        ),
        plumber_invoice=PlumberInvoiceExtraction(
            invoice_number=f"INV-{rng.randint(10_000, 99_999)}",
            vendor_name=rng.choice(PLUMBERS),
            service_date=service_date,
            cause_category=cause,
            leak_duration_days=_leak_days(scenario, rng),
            total_amount=plumber_total,
        ),
        mitigation_invoice=MitigationInvoiceExtraction(
            invoice_number=f"MIT-{rng.randint(10_000, 99_999)}",
            vendor_name=rng.choice(MITIGATORS),
            start_date=start,
            end_date=end,
            cause_description=None,  # filled from the narrative (synthdata.narratives)
            total_amount=mitigation_total,
        ),
        mitigation_line_items=lines,
        repair_estimate=estimate,
        estimate_vendor=rng.choice(CONTRACTORS),
        adjuster_notes=AdjusterNotesExtraction(
            inspection_date=inspection,
            observed_cause_category=cause,
            standing_water_observed=any(p.observation.standing_water for p in photos),
            affected_rooms=rooms,
        ),
        photos=photos,
        supported_estimate_total=round(supported_total, 2),
        messy=messy,
        mess=_mess(rng) if messy else {},
        gold_route=route,
        gold_coverage=coverage,
        gold_clauses=clauses,
    )


def generate_claims(n: int, seed: int) -> list[TruthClaim]:
    plan = _plan(n, random.Random(seed))
    return [
        _make_claim(i, scenario, split, seed) for i, (scenario, split) in enumerate(plan, start=1)
    ]
