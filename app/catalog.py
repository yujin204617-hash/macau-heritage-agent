"""按稳定 ID 区分官方构成与项目导览点。"""
BUILDINGS = """ruins-st-paul na-tcha-temple mount-fortress st-dominic lou-kau-villa
mandarins-house a-ma-temple st-lawrence guia-fortress dom-pedro-v st-joseph
st-anthony leal-senado cathedral st-augustine moorish-barracks hoi-tung-library
santa-casa old-city-wall oriental-foundation protestant-cemetery""".split()
SQUARES = """senado-square lilau-square camoes-garden a-ma-square guia-square
st-dominic-square st-paul-square cathedral-square""".split()


def overview(kb):
    names = {s["id"]: s["name"] for s in kb.sites}
    return {
        "world_heritage": {
            "year": 2005,
            "buildings": [names[i] for i in BUILDINGS] + ["三街会馆（关帝庙）"],
            "squares": [names[i] for i in SQUARES],
        },
        "outer_heritage": [v for k, v in names.items() if k not in BUILDINGS + SQUARES],
        "ich": {"count": len(kb.ich_practice["projects"]), "curated_count": len(kb.ich)},
    }
