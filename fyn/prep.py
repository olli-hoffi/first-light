"""
prep: the personalized pre-departure checklist (report §12.6 + §12.7).

Pure function, no I/O and no clock: it turns a TravelerProfile plus the route's
zones into an ordered list of checklist items. The factual basis is the
Auswärtiges-Amt advisory as fetched on 2026-06-12 (Survey-v4-Redesign.md §13);
those facts are reproduced verbatim and stamped "AA, Stand 06/2026". Anything
from general knowledge (the NCAA drone regime, booking timing) is stamped
"[verify]" so the report never launders a guess as a government fact.

Why rule-based, not LLM: visas, malaria zones and minors' documents are exactly
the facts a model must not invent. The model narrates the report around this; it
never authors this list.

The four AA levers, applied in this order:
  1. always-on (visa/passport, cash + card, CITES, insurance)
  2. self-drive / mix only (IDP + licence, arrival-day protocol, no night driving)
  3. family only (minors' documents)
  4. route-aware (malaria), plus drone, booking pressure, and diet

A returning visitor who already knows Namibia (africa_before == "know_namibia")
gets a final filter that keeps only what changed recently: the visa item, the
booking item, and a route-specific malaria block. The veteran needs no primer.
"""

from .schema import TravelerProfile

# Source stamps. AA facts carry the dated AA stamp; everything else is flagged
# for verification at the same trust level as the vault's unverified entries.
AA = "AA, Stand 06/2026"
VERIFY = "[verify]"

# Lowercased substrings in a stop's zone name that put the route inside a
# malaria zone (AA §13: year-round Zambezi/Caprivi + eastern Kavango; seasonal
# Sept-Apr northern belt). "north" catches the northern belt loosely.
_MALARIA_ZONE_CUES = ("caprivi", "zambezi", "kavango", "north")

# Months where Sesriem/Etosha beds sell out and improvising gets expensive.
_PEAK_MONTHS = ("June", "July", "August", "September")

# Diet keys that need a heads-up to set-menu lodges.
_NOTICE_DIETS = ("vegan", "vegetarian")


def _route_touches_malaria_zone(stop_zones: list[str]) -> bool:
    """True if any stop's zone name matches a malaria cue (case-insensitive)."""
    for zone in stop_zones:
        z = (zone or "").lower()
        if any(cue in z for cue in _MALARIA_ZONE_CUES):
            return True
    return False


def checklist(
    profile: TravelerProfile,
    stop_zones: list[str],
    lead_weeks: int | None = None,
) -> list[dict]:
    """Build the ordered pre-departure checklist for this traveller and route.

    Args:
        profile: the survey output. Reads travel_mode, children_ages, drone,
            travel_month, structure_level, diet, africa_before.
        stop_zones: the zone name of each stop on the route (drives malaria).
        lead_weeks: whole weeks between today and departure, or None if unknown.
            Passed in so this stays a pure function (no datetime.now here).

    Returns:
        A list of dicts, each exactly {"title", "body", "source"}.
    """
    # Each item carries a private "_keep_for_veteran" flag used only by the
    # final know_namibia filter; it is stripped before returning.
    items: list[dict] = []

    def add(title: str, body: str, source: str, *, keep_for_veteran: bool = False):
        items.append(
            {
                "title": title,
                "body": body,
                "source": source,
                "_keep_for_veteran": keep_for_veteran,
            }
        )

    # --- 1. Always-on -----------------------------------------------------
    # Visa is the one fact that changed for Germans on 01.04.2025, so the
    # veteran keeps it.
    add(
        "E-visa and passport",
        "Since April 2025 most previously visa-exempt tourists (Germans and most "
        "other Western nationalities included) need a visa for Namibia. The "
        "e-visa is the clean route: 90 days, multiple entry, applied for before "
        "you fly (visa-on-arrival exists at some borders, but do not rely on "
        "it). Your passport must stay valid 6 months past the trip and carry at "
        "least 3 blank pages. Check the rule for your own passport when you book.",
        AA,
        keep_for_veteran=True,
    )
    add(
        "Cash declaration and cards",
        "Declare cash over N$5,000 on entry. Cards work in towns and at the "
        "bigger lodges, but the distances between them are long, so carry enough "
        "cash for fuel, tips and the places that are card-shy out in the country.",
        AA,
    )
    add(
        "Souvenirs: leave the wildlife in the wild",
        "Skip anything made from an animal. CITES bans Annex I species outright "
        "and requires permits for Annex II, and a carved tusk or a skin is the "
        "kind of souvenir that gets confiscated at the airport anyway. Buy the "
        "basketwork, the textiles and the prints instead.",
        AA,
    )
    add(
        "Travel insurance with medical evacuation",
        "Take a policy that covers medical evacuation, not only treatment. Care "
        "is thin once you are away from the major centres, and the answer to a "
        "serious problem out there is often a flight to Windhoek or home. "
        "Routine operations are best planned for back in Europe.",
        VERIFY,
    )

    # --- 2. Self-drive / mix only ----------------------------------------
    if profile.travel_mode in ("self-drive", "mix"):
        add(
            "International driving permit",
            "Carry an international driving permit alongside your national "
            "licence: the AA lists it as required, not optional. Keep both in "
            "the car, since you will be asked for them at the rental desk and "
            "can be at a roadblock.",
            AA,
        )
        add(
            "Arrival day: get the pickup right",
            "Land in daylight and arrange the rental pickup or a transfer before "
            "you arrive. The AA documents robberies that follow tourists off the "
            "airport rental collection, so a pre-booked, daytime handover is the "
            "quiet move. Never get into a taxi that already has passengers in it.",
            AA,
        )
        add(
            "No driving after dark",
            "Be parked before sunset. Kudu and other game move onto the roads at "
            "dusk, livestock wanders unfenced, and a night collision out here is "
            "a long way from help. Build the day around arriving with light to "
            "spare, not racing the dark.",
            AA,
        )

    # --- 3. Family only ---------------------------------------------------
    if profile.children_ages:
        add(
            "Documents for the children",
            "Each minor needs a full birth certificate naming both parents. If "
            "one parent is travelling without the other, bring notarized consent "
            "from the absent parent. Sort this early: the certified copies and "
            "the notary take time you do not want to find at the airport.",
            AA,
        )

    # --- 4. Route-aware malaria ------------------------------------------
    # Only the full block (touched-zone case) counts as "route-specific" for the
    # veteran; the reassuring south-loop line is a primer the veteran drops.
    if _route_touches_malaria_zone(stop_zones):
        add(
            "Malaria: talk to a travel doctor",
            "Your route runs through malaria country. The AA puts year-round risk "
            "in the Zambezi/Caprivi and eastern Kavango, and seasonal risk "
            "(September to April) across the northern belt, including Tsumeb and "
            "Grootfontein. See a travel-medicine doctor about prophylaxis a few "
            "weeks ahead, and pack repellent and long sleeves for dusk.",
            AA,
            keep_for_veteran=True,
        )
    else:
        add(
            "Malaria: essentially clear on this route",
            "The centre and south are essentially malaria-free, so prophylaxis is "
            "likely unnecessary for this route. Confirm it with a travel-medicine "
            "doctor for your own circumstances before you decide.",
            AA,
        )

    # --- Drone ------------------------------------------------------------
    if profile.drone:
        add(
            "Drone: permit before you pack it",
            "Flying a drone in Namibia needs an NCAA permit, and the national "
            "parks ban them outright, so the dunes and Etosha are off limits from "
            "the air. Sort the paperwork before you travel and check the rules "
            "for each place you plan to fly.",
            f"{VERIFY} [verify NCAA]",
        )

    # --- Booking pressure -------------------------------------------------
    if profile.travel_month in _PEAK_MONTHS:
        body = (
            "You are travelling in peak season, when the beds with no "
            "alternative sell out first: inside the gate at Sesriem and the "
            "Etosha rest camps. Book those two now and fit the flexible nights "
            "around them."
        )
        if lead_weeks is not None and lead_weeks < 16:
            body = (
                f"You are travelling in peak season and you are at {lead_weeks} "
                "weeks out, so the beds with no alternative are the urgent ones: "
                "inside the gate at Sesriem and the Etosha rest camps. Try those "
                "first, today, and build the flexible nights around whatever you "
                "can still get."
            )
        if profile.structure_level == "improvise":
            body += (
                " Improvising in peak season costs real money: the rooms left "
                "late are the expensive ones, and the cheap nights are gone."
            )
        add("Book the pinch-points now", body, VERIFY, keep_for_veteran=True)

    # --- Diet -------------------------------------------------------------
    if any(d in _NOTICE_DIETS for d in profile.diet):
        add(
            "Tell the lodges about the diet",
            "Many lodges run a set-menu kitchen, so flag vegetarian or vegan when "
            "you book, ideally a few days ahead, not on arrival. If you are "
            "self-catering, stock up in the bigger towns (Windhoek, Swakopmund, "
            "Tsumeb): the village shops thin out fast once you are on the road.",
            VERIFY,
        )

    # --- Final filter: the veteran needs no primer ------------------------
    if profile.africa_before == "know_namibia":
        items = [it for it in items if it["_keep_for_veteran"]]

    # Strip the private flag; the public contract is exactly three keys.
    return [
        {"title": it["title"], "body": it["body"], "source": it["source"]}
        for it in items
    ]
