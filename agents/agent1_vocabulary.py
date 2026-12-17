"""
Fixed vocabulary Agent1's CLIP zero-shot layer scores images against.

Tailored to Pâtisserie Madame Rekik: an artisanal Tunisian pastry house
founded in Sfax in 1981 by Soufia Rekik, now led by her daughter Najla.
Positioning is "tradition + modernité" -- 40+ years of heritage
savoir-faire, ISO 9001 quality, wedding/celebration cakes, gift coffrets,
and signature product lines (baklawa, samsa, macarons, chocolate).

CLIP doesn't invent labels -- it only ranks how well an image matches a
list of candidate text descriptions you give it. This module IS that
list. It mirrors the schema in prompts/agent1_labeling_prompt.md so
CLIP's structured baseline and the LLM's free-form descriptive layer
(Gemini/Ollama) merge into one consistent tag shape -- see
agents/agent1_image_labeling.py for how the two layers combine.

Extend these lists as the brand's content categories grow (new product
lines, new campaign themes, etc.). No code changes needed anywhere
else -- integrations/clip_labeler.py always re-reads this module fresh.
"""

CATEGORIES = [
    "produit",               # single pastry / close-up shot
    "coffret_cadeau",        # gift box / assortment arrangement
    "gateau_evenementiel",   # wedding, birthday, or celebration cake
    "atelier_savoir_faire",  # workshop / artisan at work
    "boutique",              # storefront / point of sale
    "mise_en_scene",         # styled table / lifestyle shot
    "portrait",              # people: artisan, family, customer
]

MOOD_TAGS = [
    "tradition",
    "savoir-faire",
    "heritage",
    "artisanat",
    "gourmandise",
    "raffinement",
    "fete",
    "celebration",
    "authenticite",
    "convivialite",
    "douceur",
    "terroir",
    "modernite",
    "luxe",
    "mariage",
    # signature product lines -- lets Agent3 match campaign context
    # (e.g. an Aid or wedding-season calendar event) straight to the
    # right product photos, no separate product taxonomy needed.
    "baklawa",
    "samsa",
    "macaron",
    "chocolat",
]

# CLIP zero-shot works as a comparison between candidates, so "has
# people" is scored as a two-way choice rather than a single threshold.
# Kept as bare phrases (no "a photo of" prefix) -- CLIP_PROMPT_TEMPLATE
# below adds that wrapper for every candidate, these included.
PEOPLE_PROMPTS = {
    True: "people",
    False: "no people, only objects or landscape",
}

# CLIP was trained on "a photo of X" style captions, so wrapping bare
# vocabulary words like this measurably improves zero-shot accuracy over
# embedding them raw. Every candidate list above goes through this same
# template before being embedded.
CLIP_PROMPT_TEMPLATE = "a photo of {label}"
