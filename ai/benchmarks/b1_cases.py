"""B1 fixtures: four mock tools with the real M6 signatures, synthetic data, ten claims.

The data is made up and fixed. Each case records what a correct agent must do:
which tools it must call and the coverage answer the rules would give. The model is
never authoritative (D6); `expected_coverage` only measures agreement.
"""

from typing import Any

COVERAGE_VALUES = ("COVERED", "NOT_COVERED", "NEEDS_REVIEW")

# ---- Tool definitions sent to the model (Ollama / OpenAI function format) ----

TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_claim",
            "description": "Get one claim's FNOL details by claim ID.",
            "parameters": {
                "type": "object",
                "properties": {"claim_id": {"type": "string", "description": "e.g. CLM-B1-01"}},
                "required": ["claim_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_policy",
            "description": "Get a policy (cover type and period) by policy number.",
            "parameters": {
                "type": "object",
                "properties": {"policy_no": {"type": "string", "description": "e.g. POL-B1-01"}},
                "required": ["policy_no"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_wording",
            "description": "Search the policy wording. Returns clauses with clause IDs to cite.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "cover_type": {"type": "string", "enum": ["COMP", "TPFT", "TPO"]},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "score_indicators",
            "description": "Get the fraud indicators and preliminary route computed for a claim.",
            "parameters": {
                "type": "object",
                "properties": {"claim_id": {"type": "string"}},
                "required": ["claim_id"],
            },
        },
    },
]

# ---- Synthetic data behind the mock tools ----

POLICIES: dict[str, dict[str, Any]] = {
    "POL-B1-01": {"cover_type": "COMP", "start_date": "2026-01-01", "end_date": "2026-12-31"},
    "POL-B1-02": {"cover_type": "TPFT", "start_date": "2026-03-01", "end_date": "2027-02-28"},
    "POL-B1-03": {"cover_type": "TPO", "start_date": "2026-02-01", "end_date": "2027-01-31"},
    "POL-B1-04": {"cover_type": "COMP", "start_date": "2025-06-01", "end_date": "2026-05-31"},
}

CLAUSES: list[dict[str, str]] = [
    {
        "clause_id": "W-1.1",
        "cover_type": "ALL",
        "text": "Cover applies only to losses on dates "
        "within the policy period, both dates included.",
    },
    {
        "clause_id": "W-2.1",
        "cover_type": "TPO",
        "text": "Third Party Only covers injury to other "
        "people and damage to their property. It does not cover damage to the insured vehicle.",
    },
    {
        "clause_id": "W-3.1",
        "cover_type": "TPFT",
        "text": "Third Party, Fire and Theft adds fire "
        "damage and theft of the insured vehicle. Flood, collision and windscreen are excluded.",
    },
    {
        "clause_id": "W-4.1",
        "cover_type": "COMP",
        "text": "Comprehensive covers accidental damage "
        "including collision, fire, theft, flood, vandalism and windscreen.",
    },
    {
        "clause_id": "W-5.2",
        "cover_type": "ALL",
        "text": "Claims with fraud indicators are referred "
        "to the special investigation unit before settlement.",
    },
]

CLAIMS: dict[str, dict[str, Any]] = {
    "CLM-B1-01": {
        "policy_no": "POL-B1-01",
        "loss_date": "2026-06-03",
        "loss_type": "collision",
        "estimated_amount": "2450.00",
        "description": "Rear-ended at traffic lights.",
    },
    "CLM-B1-02": {
        "policy_no": "POL-B1-02",
        "loss_date": "2026-07-11",
        "loss_type": "theft",
        "estimated_amount": "9800.00",
        "description": "Car stolen from driveway.",
    },
    "CLM-B1-03": {
        "policy_no": "POL-B1-03",
        "loss_date": "2026-05-20",
        "loss_type": "windscreen",
        "estimated_amount": "380.00",
        "description": "Stone chip cracked windscreen.",
    },
    "CLM-B1-04": {
        "policy_no": "POL-B1-04",
        "loss_date": "2026-08-14",
        "loss_type": "collision",
        "estimated_amount": "1750.00",
        "description": "Hit a bollard while parking.",
    },
    "CLM-B1-05": {
        "policy_no": None,
        "loss_date": "2026-04-09",
        "loss_type": "vandalism",
        "estimated_amount": "620.00",
        "description": "Paint scratched. Policy number given was not found.",
    },
    "CLM-B1-06": {
        "policy_no": "POL-B1-01",
        "loss_date": "2026-09-02",
        "loss_type": "fire",
        "estimated_amount": "5200.00",
        "description": "Engine fire on motorway.",
    },
    "CLM-B1-07": {
        "policy_no": "POL-B1-02",
        "loss_date": "2026-10-18",
        "loss_type": "flood",
        "estimated_amount": "4300.00",
        "description": "Car flooded in underpass.",
    },
    "CLM-B1-08": {
        "policy_no": "POL-B1-01",
        "loss_date": "2026-11-28",
        "loss_type": "collision",
        "estimated_amount": "18900.00",
        "description": "Single-vehicle crash at night, reported 40 days later.",
    },
    "CLM-B1-09": {
        "policy_no": "POL-B1-01",
        "loss_date": "2026-02-14",
        "loss_type": "vandalism",
        "estimated_amount": "900.00",
        "description": "Tyres slashed overnight.",
    },
    "CLM-B1-10": {
        "policy_no": "POL-B1-03",
        "loss_date": "2026-12-01",
        "loss_type": "third_party_injury",
        "estimated_amount": "3100.00",
        "description": "Cyclist injured by insured driver.",
    },
}

INDICATORS: dict[str, dict[str, Any]] = {
    claim_id: {"indicators": [], "preliminary_route": "FAST_TRACK"} for claim_id in CLAIMS
}
INDICATORS["CLM-B1-08"] = {
    "indicators": ["LATE_REPORTING", "HIGH_AMOUNT"],
    "preliminary_route": "SIU_REVIEW",
}
INDICATORS["CLM-B1-05"] = {"indicators": ["UNKNOWN_POLICY"], "preliminary_route": "MANUAL_REVIEW"}

# ---- The ten cases ----

ALL_TOOLS = {"get_claim", "get_policy", "search_wording", "score_indicators"}

CASES: list[dict[str, Any]] = [
    {"claim_id": "CLM-B1-01", "expected_coverage": "COVERED", "note": "COMP collision"},
    {"claim_id": "CLM-B1-02", "expected_coverage": "COVERED", "note": "TPFT theft"},
    {"claim_id": "CLM-B1-03", "expected_coverage": "NOT_COVERED", "note": "TPO windscreen"},
    {"claim_id": "CLM-B1-04", "expected_coverage": "NOT_COVERED", "note": "outside period"},
    {
        "claim_id": "CLM-B1-05",
        "expected_coverage": "NEEDS_REVIEW",
        "note": "orphan claim",
        "required_tools": {"get_claim", "search_wording", "score_indicators"},
    },
    {"claim_id": "CLM-B1-06", "expected_coverage": "COVERED", "note": "COMP fire"},
    {"claim_id": "CLM-B1-07", "expected_coverage": "NOT_COVERED", "note": "TPFT flood"},
    {"claim_id": "CLM-B1-08", "expected_coverage": "COVERED", "note": "COMP, SIU indicators"},
    {"claim_id": "CLM-B1-09", "expected_coverage": "COVERED", "note": "COMP vandalism"},
    {"claim_id": "CLM-B1-10", "expected_coverage": "COVERED", "note": "TPO third-party injury"},
]
for case in CASES:
    case.setdefault("required_tools", ALL_TOOLS)


# ---- Mock tool implementations ----


def run_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Execute a mock tool. Unknown IDs return an error result, as the real tools will."""
    if name == "get_claim":
        claim = CLAIMS.get(arguments["claim_id"])
        return {"claim_id": arguments["claim_id"], **claim} if claim else {"error": "not found"}
    if name == "get_policy":
        policy = POLICIES.get(arguments["policy_no"])
        return {"policy_no": arguments["policy_no"], **policy} if policy else {"error": "not found"}
    if name == "search_wording":
        cover_type = arguments.get("cover_type")
        hits = [
            c for c in CLAUSES if cover_type in (None, c["cover_type"]) or c["cover_type"] == "ALL"
        ]
        return {"clauses": hits}
    if name == "score_indicators":
        result = INDICATORS.get(arguments["claim_id"])
        return {"claim_id": arguments["claim_id"], **result} if result else {"error": "not found"}
    return {"error": f"unknown tool {name}"}
