"""
survey_config — static datasets the v4 wizard renders: hover explainers, the
budget guardrail's cost floors, and the one-off price tags (shared with
fyn/costs.py so the wizard's live math and the report's table never drift).

Explainer copy is education-in-place (the hover layer, spec §3): superlatives
only where they survive checking; the soft phrasings ("widely considered",
"by the usual telling") are deliberate. [verify] discipline applies before launch.
"""

from fyn.costs import ONE_OFF_PRICES_EUR as ONE_OFFS

# Per-day EUR floors that trigger the R3b inline warning when the running
# per-day budget falls below them. [ASSUMPTION] values, same trust level as costs.py.
COST_FLOORS = {
    "sleep_fly_in": 350,      # fly-in travel mode (remote flown camps)
    "comfort_first": 250,     # "comfort is non-negotiable"
    "tour_private": 300,      # private-guide tour style
}

# What each month actually does to the country: shown under the month question the
# moment a month is picked (Oliver's feedback: the claim needs the explanation).
# Indicative, brand voice, [verify] discipline applies.
MONTH_NOTES = {
    "January": "Peak green season: hot, afternoon storms, baby antelope everywhere, migrant birds in, lush bush hiding the game. Half-price beds. The far north can flood.",
    "February": "The greenest month: dramatic skies, calving plains game, birding at its best, scattered wildlife. Hot in the south. Roads in the north need respect.",
    "March": "Late rains: the land stays green, the storms thin out, the crowds are nowhere. Game still spread wide. Good value everywhere.",
    "April": "The handover month: rains ending, dust settled, everything still green but drying. Warm days, cooling nights, few tourists. Quietly excellent.",
    "May": "Early dry season: clear skies, mild days, game starting to gather at water. Nights get properly cold in the desert. The smart traveller's month.",
    "June": "Dry, cold nights (around freezing in the south), reliable game at waterholes, high-season bookings starting. Pack warm for the mornings.",
    "July": "Peak season: the surest game viewing, cold desert nights, busy lodges and full camps. Book the famous beds months ahead.",
    "August": "Peak season at full tilt: waterholes crowded with game (and vehicles at the famous ones), cold mornings, warm days. Booking pressure is real.",
    "September": "Late dry season: the best game month of all as water shrinks, days warming fast. Still busy. The pans shimmer.",
    "October": "Hot and bone dry: dense game at the last water, hazy heat by afternoon, the south already baking. High reward if you handle heat.",
    "November": "The build-up: heat, the first dramatic storms, game still concentrated early in the month. Prices drop, crowds go home.",
    "December": "Early green season: storms, newborn springbok, returning migrant birds, hot days. Quiet parks except over the holidays themselves.",
}

EXPLAINERS = {
    # — landscape images (L1) —
    "sossusvlei": "Star dunes among the highest on earth, in what's widely considered the world's oldest desert. Deadvlei's 900-year-old dead camelthorns stand on white clay below them.",
    "fish_river": "Africa's largest canyon, by the usual telling second on earth after the Grand Canyon: 160 km long, half a kilometre deep.",
    "spitzkoppe": "Granite peaks 700 million years old rising straight off the plain, with rock arches you can stand under at sunset.",
    "kolmanskop": "A diamond-rush town abandoned in the 1950s. The Namib has been moving back in ever since, room by room.",
    "skeleton_coast": "Fog, surf, shipwrecks and seal colonies on the shore Portuguese sailors called the gates of hell.",
    "quiver_trees": "Aloes the San cut for quivers, growing out of black dolerite near Keetmanshoop. Best at last light.",
    "epupa": "The Kunene drops through palm-lined falls on the Angolan border, deep in Himba country.",
    "moon_landscape": "Badlands carved by the Swakop river, dotted with welwitschias that have sat there a thousand years and more.",
    # — people & past (P1) —
    "himba": "Semi-nomadic pastoralists of the far northwest, known for the ochre paste that colours skin and hair.",
    "san": "Among the oldest continuous cultures on earth. Tracking and stories at the living museums around Tsumkwe.",
    "rock_art": "Twyfelfontein holds one of Africa's largest rock-engraving galleries, a UNESCO World Heritage site.",
    "german_layer": "Jugendstil facades, Apfelstrudel and a complicated history, mostly in Swakopmund and Lüderitz.",
    "diamond_rush": "Kolmanskop and the forbidden zone: the desert took the towns back when the diamonds moved south.",
    "independence": "The long road from German colony through South African rule to 1990, told in Windhoek's museums and memorials.",
    "modern": "Katutura's markets, kapana grills and the everyday Windhoek most tourists drive past.",
    "roots": "Family history in Namibia? Farm registers, archives and church books can often be traced.",
    # — adventure (A1) —
    "canyon_trail": "85 km and four to five days through Africa's largest canyon, cool season only (May to mid-September). You carry everything.",
    "day_hikes": "Waterberg trails, dune climbs at first light, Sesriem's canyon floor. Big views, no backpack.",
    "overlanding": "Real 4x4 routes: Van Zyl's Pass and the Kaokoland tracks. Two vehicles minimum, no schedule.",
    "sandboard_quad": "Swakopmund's dune belt: sandboards, quads and a faceful of the Namib.",
    "kayak": "Kayaking with Pelican Point's seals, or a mokoro on the Okavango panhandle.",
    "horseback": "Multi-day rides through the Khomas Hochland or along the desert edge.",
    "climbing": "Granite at Spitzkoppe is the country's classic rock. Bring sun sense.",
    # — wildlife branch (W2/W4) —
    "come_to_me": "Etosha logic: park at a waterhole and let the animals arrive. Floodlit hides after dark.",
    "earned": "On foot behind a tracker, long empty drives, no guarantees. The search is the point.",
    "both_anchor": "One reliable chapter, one wild one: the classic Etosha plus Damaraland shape.",
    "centres_feature": "Carnivore conservation reserves offer close encounters plus the real story of farmland conflict.",
    # — sleep styles (Q5) —
    "camping": "Campsites under real darkness, from NWR basics to private sites with a kitchen block.",
    "self-catering": "Guest farms and cottages: your own kitchen, your own pace, often the best value.",
    "lodge": "Catered comfort from honest mid-range to full luxury. Dinner is part of the evening.",
    "fly-in": "Remote camps reached by light aircraft. The far northwest without the corrugation.",
    # — one-offs the guardrail prices (keys must exist in ONE_OFFS) —
    "balloon": "A dawn balloon over the dune sea, then breakfast in the desert. Several hundred euros a seat.",
    "rhino_tracking": "On foot behind Save-the-Rhino trackers in Damaraland. Early start, real chance of a blank day.",
    "sandwich_harbour": "Dunes dropping straight into the Atlantic, reached by 4x4 at low tide.",
    "marine_cruise": "Walvis Bay by boat: dolphins, seals on the jetty, pelicans on deck.",
}
