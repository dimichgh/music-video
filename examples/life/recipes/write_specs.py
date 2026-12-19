"""Life recipe: write <album>/prompts/plates/<slug>.json and prompts/chains/<slug>.json for the eight tracks after the pilot.
Each plate: a scene line (framing first). Tags steer the edit: wide, sky, abstract, detail, figure, hero, sym."""
import json
from pathlib import Path

import os
T = Path(os.environ["MV_ALBUM"]).expanduser() / "prompts"
P = {}
C = {}

P["01-without-warning"] = [
 ("storm-corona", "wide sky hero sym", "Extreme wide shot of a vast violet thunderhead over a black sand plain, a perfect luminous ring of violet light glowing inside the clouds like an eclipse corona, faint veins of lightning inside the cloud"),
 ("bronze-head-close", "detail hero", "Medium close-up of a colossal weathered bronze head of a woman with closed eyes rising from black sand, the storm-lit metal catching magenta light, sand streaming across its cheek in the wind"),
 ("silk-storm", "abstract detail", "Wide shot of long ribbons of crimson silk whipping and twisting in a violent wind above black dunes, lit from behind by violet lightning glow"),
 ("dancers-ridge", "figure", "Extreme wide shot of a line of dancer silhouettes on the crest of a black dune, arms flung up, against a sky of violet storm light"),
 ("obsidian-monoliths", "wide", "Wide shot of a field of tall polished obsidian monoliths standing in black sand, each reflecting magenta lightning, receding into violet haze"),
 ("sand-macro", "abstract", "Macro shot of black volcanic sand ripples with grains streaming in the wind, glints of violet and silver light on every grain"),
 ("walker-storm", "figure hero", "Wide shot from behind of a lone figure in a flowing dark robe walking toward the bronze head in the distance, the robe and a crimson scarf streaming sideways in the wind, violet storm sky"),
 ("drummers-plain", "figure", "Wide shot of distant silhouettes of drummers seated in a ring on the black plain, magenta light flaring in the clouds above them"),
 ("crimson-banners", "detail", "Low-angle wide shot of tall crimson banners on black poles snapping in the storm wind against swirling violet clouds"),
 ("mirror-pool", "sym wide", "Wide shot of a still black pool in the volcanic sand reflecting the violet ring of light in the storm clouds, a perfect reflection"),
 ("mask-ring", "wide hero sym", "Wide shot of a ring of colossal bronze masks standing upright around a circle of black sand, lit by violet storm light, wind-blown sand between them"),
 ("aerial-plain", "wide sym", "Aerial view high above the black sand plain at night, the storm's violet glow lighting the clouds below, the ring of bronze masks a tiny circle far down"),
 ("silver-vortex", "abstract", "Close-up of glittering silver dust swirling in a slow vortex against a black and violet background, lit by flashes of distant light"),
 ("dancer-spin", "figure detail", "Medium shot of a dancer in silhouette mid-spin, a long crimson cloth flaring out around them, backlit by violet lightning glow, no face visible"),
 ("horizon-glow", "wide sky", "Extreme wide shot of the black plain with the storm opening on the far horizon into a band of electric magenta light, the bronze head a small shape far away"),
 ("storm-eye", "sky sym", "Extreme wide shot looking up into the centre of a circular violet storm cloud, a calm eye of silver starlight in the middle"),
 ("dune-shaft", "wide", "Wide shot of sweeping black dunes with a single shaft of silver light falling through the violet clouds onto their crests"),
 ("silk-macro", "abstract detail", "Close-up of crimson silk rippling violently in the wind, violet light sliding along its folds against black"),
]
C["01-without-warning"] = {"base": "world-test", "steps": [
 "the centre picture is now seen through a round opening in a wall of black volcanic rock, the rough rim of the opening glinting with violet light",
 "the black rock wall is the inside of a vast cave whose mouth is a perfect circle, crimson silk ribbons blowing in through it",
 "the circular cave mouth is set in the face of a towering black cliff under a violet storm, lightning glowing inside the clouds",
 "the black cliff is a small island rising from a sea of violet storm clouds, seen from far above",
 "the sea of storm clouds glows inside a gigantic ring of violet light hanging in black space, faint stars around it"]}

P["02-beneath-the-weight"] = [
 ("giant-profile", "detail hero", "Medium wide shot of the colossal reclining stone figure's head in profile, eyes closed, lying on the dunes, cold blue starlight on smooth stone, mist pooling beneath"),
 ("milky-way-dunes", "wide sky sym", "Extreme wide shot of an indigo dune sea under a brilliant arc of the Milky Way, a faint pale crescent ring low on the horizon"),
 ("lantern-walker", "figure hero", "Wide shot of a lone robed silhouette carrying a small amber lantern across moonless indigo dunes, a long trail of footprints behind"),
 ("stone-palm", "detail hero", "Medium shot of a colossal stone hand resting palm up on the sand, a tiny amber lantern glowing in its palm, starlight on the stone"),
 ("stone-spheres", "wide", "Wide shot of enormous smooth stone spheres resting half-sunk in indigo dunes in a long row, starlight on their curves, low mist"),
 ("mist-valley", "wide", "Extreme wide shot of a valley between indigo dunes filled with a sea of low mist under the stars"),
 ("star-trails", "sky sym", "Wide shot of circular star trails wheeling above a single standing stone arch in the indigo desert, long exposure"),
 ("cave-mouth", "wide sym", "Wide shot from inside a sapphire-blue sandstone cave looking out through its round mouth at the starry desert"),
 ("indigo-silk", "abstract detail", "Medium wide shot of a long panel of deep indigo silk floating slowly above the dunes in the night air, catching faint starlight"),
 ("giants-aerial", "wide sym", "Aerial view of several colossal reclining stone figures lying across the indigo dunes like a sleeping family, seen from high above at night, mist between them"),
 ("amber-window", "detail", "Wide shot of a small round window glowing amber in a dark domed mud building alone in the indigo desert under the stars"),
 ("sand-night", "abstract", "Macro shot of fine sand grains sliding down a dune face at night, glinting cold blue in the starlight"),
 ("crescent-arch", "sky hero", "Extreme wide shot of a thin crescent moon rising inside a tall natural rock arch in the indigo desert, mist below"),
 ("figure-shoulder", "figure", "Wide shot of a tiny robed figure sitting on the shoulder of the reclining stone giant, looking up at the Milky Way"),
 ("caravan-night", "figure wide", "Extreme wide shot of a distant caravan of camels and robed silhouettes crossing an indigo dune ridge under the stars, a single amber lantern at its head"),
 ("blue-dust", "abstract", "Close-up of luminous blue dust drifting slowly in the dark like a nebula, with a single amber spark"),
 ("dawn-hint", "wide sky", "Extreme wide shot of the indigo desert with the faintest line of deep blue dawn on the horizon behind the reclining giant, stars fading"),
]
C["02-beneath-the-weight"] = {"base": "world-test", "steps": [
 "the centre picture is now the view through a perfectly round opening in a sapphire-blue sandstone wall, the rim softly lit by starlight",
 "the sandstone wall is the inside of a quiet domed cave chamber, its floor a still pool reflecting the round opening, deep indigo shadows",
 "the cave chamber lies inside a lone round sandstone butte standing in the indigo desert under the Milky Way",
 "the butte is one of many scattered across an endless indigo dune sea under a brilliant arc of the Milky Way",
 "seen from very high above, the dark desert curves away at the edge of the Earth, the Milky Way arching overhead, a thin blue glow on the horizon"]}

P["03-into-the-unknown"] = [
 ("fog-wall", "figure wide", "Extreme wide shot of a vast wall of pale fog standing at the edge of a silver salt flat under the full moon, a single tiny robed figure facing it"),
 ("colonnade-low", "wide hero", "Low-angle wide shot down the length of a towering sandstone arch colonnade, its arches vanishing into fog, moonlight striping the salt between them"),
 ("moon-halo", "sky sym", "Extreme wide shot of a huge full moon inside a wide luminous halo ring above a silver salt flat, thin clouds glowing around it"),
 ("caravan-shadows", "figure", "Extreme wide shot of a lone caravan of three robed silhouettes and a camel crossing an endless silver salt flat, their long moon shadows stretching beside them"),
 ("salt-hex", "abstract sym", "Top-down shot of the white salt crust forming giant hexagonal tiles in silver moonlight, a single line of footprints crossing them"),
 ("lantern-poles", "wide", "Wide shot of a line of small silver lanterns on tall poles leading into fog across the salt flat, each glowing cold white"),
 ("silver-silk", "abstract detail", "Medium wide shot of a long silver-grey silk banner rippling slowly in the night air above the salt flat, catching the moonlight"),
 ("mirror-figure", "figure sym", "Wide shot of a lone figure in pale robes standing on a thin sheet of water on the salt flat, perfectly mirrored, the full moon above and below"),
 ("arch-fog", "hero", "Wide shot of a single freestanding sandstone arch standing alone in the fog, faint moonlight glowing through it, the salt flat empty around it"),
 ("moon-path", "wide", "Extreme wide shot of a path of moonlight shimmering across a wet salt flat toward the horizon, a distant arch in silhouette"),
 ("stars-salt", "sky", "Wide shot of a deep star field above the silver salt flat, the Milky Way faint behind thin moonlit clouds"),
 ("silver-dunes", "wide", "Extreme wide shot of rolling silver-white gypsum dunes under moonlight, long blue-black shadows, a lone set of footprints"),
 ("stone-ring", "sym figure", "Top-down shot of a giant circle of pale stones laid on the salt flat in a perfect ring, moonlit, a single figure standing at its centre"),
 ("fog-macro", "abstract", "Close-up of fog tendrils curling slowly in moonlight against darkness, silver and pearl"),
 ("camel-shadow", "detail", "Wide shot of the long moon shadow of a camel and its robed rider stretched across the silver salt, the travellers themselves at the edge of the frame"),
 ("arch-moon", "hero sym", "Wide shot of a tall sandstone arch silhouetted against the full moon, the moon perfectly framed inside the arch"),
 ("silver-void", "wide figure", "Extreme wide shot of the salt flat meeting a sky of soft fog at the horizon so the two blend into one silver void, a tiny figure walking into it"),
]
C["03-into-the-unknown"] = {"base": "world-test", "steps": [
 "the centre picture is now seen through a tall round opening in a weathered sandstone wall, the stone rim silver in the moonlight",
 "the sandstone wall belongs to a lone round tower standing on the silver salt flat, fog drifting around its base",
 "the round tower is one of several standing far apart across the moonlit salt flat, a wall of pale fog beyond",
 "the salt flat lies at the bottom of a vast circular crater whose rim glows silver under the full moon",
 "seen from high above at night, the moonlit crater is a perfect silver ring in a dark land, thin clouds drifting below the camera"]}

P["04-not-yet"] = [
 ("banners-close", "detail", "Medium wide shot of enormous saffron and indigo cloth banners snapping straight out in a strong wind from tall poles, a blue-hour sky behind"),
 ("horses-gallop", "figure detail", "Wide shot of three dark horses galloping across a windswept plateau of golden grass at blue hour, manes streaming, seed fluff in the air"),
 ("stones-low", "hero", "Low-angle wide shot looking up at colossal standing stones in a circle on the crest of a hill, tall grass streaming around their feet, the sky deep cobalt with a pale gold ring-shaped opening in the clouds"),
 ("grass-macro", "abstract detail", "Close-up of tall golden grass bending hard in the wind, seed heads glowing in the last warm light, a cobalt sky soft behind"),
 ("cloud-ring", "sky sym", "Extreme wide shot of a vast ring-shaped opening in heavy cobalt clouds glowing pale gold at its edges above a dark plateau"),
 ("figure-ridge", "figure hero", "Wide shot from behind of a lone figure standing on a high ridge in a saffron cloak that streams out sideways in the wind, looking over a valley at blue hour"),
 ("plateau-aerial", "wide sym", "Aerial view of the windswept plateau at blue hour, the circle of standing stones a tiny ring on the crest, waves of wind moving through the golden grass"),
 ("saffron-sky", "abstract sky", "Wide shot of a single enormous saffron silk cloth flying free high in the cobalt sky above the plateau, catching the first warm light"),
 ("dancers-stones", "figure", "Wide shot of a ring of dancer silhouettes in flowing indigo robes on the hilltop among the standing stones, robes flaring in the wind, blue-hour sky"),
 ("horizon-sliver", "wide", "Extreme wide shot of the plateau's far edge with the first thin sliver of warm saffron light on the horizon under a deep cobalt sky, three tiny riders"),
 ("carved-stone", "detail hero", "Medium shot of a colossal standing stone carved with a calm abstract face, wind-blown grass at its base, cobalt light"),
 ("seed-wind", "abstract", "Close-up of golden seed fluff and dust streaming sideways through the air against a deep blue background, backlit"),
 ("horse-ridge", "figure hero", "Wide shot of a single horse standing still on a ridge, silhouetted against a cobalt and saffron sky, its mane blowing"),
 ("banner-avenue", "sym wide", "Extreme wide symmetrical shot of a long avenue of tall poles with streaming saffron and indigo banners leading to the stone circle on the horizon"),
 ("blue-ridges", "wide sky", "Extreme wide shot of layered cobalt mountain ridges at blue hour, mist in the valleys, a warm glow behind the furthest ridge"),
 ("drums-grass", "detail", "Medium shot of large hand drums wrapped in saffron cloth standing in the grass beside the stones, blue hour"),
 ("grass-sea", "wide", "Extreme wide shot of an endless golden grassland rippling in waves under a deep cobalt sky, a ring of pale light in the clouds"),
]
C["04-not-yet"] = {"base": "world-test", "steps": [
 "the centre picture is now seen through a round gap between two colossal standing stones, their rough grey sides framing the view, grass streaming at their feet",
 "the two stones are part of a great stone circle on a hilltop, seen from just outside it at blue hour, banners streaming in the wind",
 "the hilltop rises from a windswept plateau of golden grass under a deep cobalt sky, riders far away",
 "the plateau is ringed by layered cobalt mountains, a ring-shaped opening in the clouds glowing pale gold above",
 "seen from high above the clouds, the ring-shaped opening looks down on the plateau far below, the cloud tops lit cobalt and gold"]}

P["05-the-first-light"] = [
 ("ring-sun", "hero sym", "Wide shot of the colossal bronze ring sculpture on the dune crest with the rising sun blazing exactly inside it, golden haze, long shadows"),
 ("dune-ridges", "wide", "Extreme wide shot of rolling red-gold dune ridges at sunrise, razor-sharp crests, deep blue shadows in the troughs"),
 ("dancers-arms", "figure hero", "Wide shot of a line of dancer silhouettes with raised arms on a near dune ridge against the blazing sunrise"),
 ("birds-sun", "sky", "Wide shot of a flock of birds crossing in front of the huge rising sun over the dunes, golden haze"),
 ("sand-stream", "abstract detail", "Close-up of golden sand streaming off a dune crest in the morning wind, backlit by the low sun so every grain glows"),
 ("long-shadow", "figure", "Wide shot of a lone robed figure on a dune crest casting an enormously long blue shadow down the slope at sunrise"),
 ("bronze-heads", "detail hero", "Wide shot of three colossal polished bronze heads with closed eyes half buried in red-gold sand, the sunrise lighting their faces gold"),
 ("gold-silk", "abstract", "Medium wide shot of a long gold silk cloth floating and rippling in the air above the dunes, the rising sun shining through it"),
 ("aerial-dunes", "wide sym", "Aerial view looking down on endless red-gold dune ridges at sunrise, their shadows forming flowing patterns, a tiny caravan crossing"),
 ("sun-edge", "sky wide", "Extreme wide shot of the sun's first edge breaking the horizon over a flat sea of dunes, a bright starburst, apricot sky"),
 ("drummers-dawn", "figure", "Wide shot of silhouettes of drummers seated in a semicircle on a dune at sunrise, large drums, dust in the golden air"),
 ("oasis-mirror", "sym", "Wide shot of a small still oasis pool between dunes reflecting the sunrise and the bronze ring on the ridge"),
 ("footprints", "detail", "Low-angle close-up of a line of footprints climbing a sunlit dune toward the bright sky"),
 ("golden-mist", "wide", "Extreme wide shot of morning mist lying in the dune valleys glowing gold as the sun rises, the ridges emerging like islands"),
 ("dancer-spin", "figure detail", "Medium shot of a dancer silhouette spinning with an apricot cloth flaring around them against the sun, no face visible"),
 ("light-rays", "wide sky", "Wide shot of shafts of golden sunlight raking through dust above the dunes, the bronze ring glowing on the horizon"),
 ("dunes-v", "sym", "Extreme wide symmetrical shot of two great dunes framing the rising sun between them, a perfect V of light"),
]
C["05-the-first-light"] = {"base": "world-test", "steps": [
 "the centre picture is now seen through a perfectly round opening in a smooth wall of red sandstone glowing in the sunrise",
 "the sandstone wall is the inside of a narrow slot canyon whose walls curve in glowing waves of orange and gold, light pouring from above",
 "the canyon cuts through a vast plateau of red-gold rock, seen from its rim at sunrise, long shadows across the stone",
 "the plateau sits in an ocean of rolling dunes glowing gold under the rising sun, birds crossing the sky",
 "seen from high above, the desert's dunes form golden waves to the horizon, the low sun a blazing disc on the edge of the Earth"]}

P["055-i-keep-me"] = [
 ("window-beam", "hero sym", "Wide shot of a perfectly circular window in a smooth terracotta adobe wall, a strong shaft of morning light pouring through it into a dim hall, dust motes in the beam"),
 ("courtyard-aerial", "sym wide", "Top-down aerial view into a square terracotta courtyard with a round pool at its centre reflecting the sky, palm shadows across the walls"),
 ("silk-corridor", "wide sym", "Wide shot down a long adobe corridor hung with pale saffron and cream silk panels gently moving, warm morning light from openings along the side"),
 ("palm-shadows", "abstract detail", "Close-up of the shadows of palm fronds moving across a smooth terracotta wall in warm morning light"),
 ("figure-seated", "figure", "Wide shot of a small robed figure seated cross-legged in the shade of a terracotta arch, a shaft of sunlight on the floor before them, peaceful"),
 ("pool-mirror", "sym hero", "Wide symmetrical shot of a long still reflecting pool in the courtyard mirroring the round window and the terracotta walls"),
 ("adobe-towers", "wide", "Wide shot of the palace's rounded mud-brick towers with protruding palm-wood beams against a soft pale morning sky"),
 ("stair-skylight", "detail", "Wide shot of a curving terracotta staircase with soft morning light falling down it from a round skylight"),
 ("water-jars", "detail", "Medium shot of tall terracotta water jars standing in a row along a sunlit wall, soft shadows"),
 ("silk-macro", "abstract", "Close-up of cream and saffron silk moving softly in a warm breeze, sunlight glowing through the cloth"),
 ("garden-court", "wide", "Wide shot of an inner garden courtyard with date palms and a round fountain, terracotta walls, small birds drinking at the fountain, morning light"),
 ("doorways", "sym", "Wide symmetrical shot looking through a sequence of rounded terracotta doorways, one inside the other, leading to a bright garden"),
 ("figure-window", "figure hero", "Wide shot of a robed figure in silhouette standing in front of the great circular window, the morning light behind them"),
 ("rooftops", "wide sky", "Extreme wide shot from the palace rooftop over a town of terracotta domes and towers in soft morning haze"),
 ("dust-beam", "abstract", "Close-up of golden dust motes hanging in a shaft of morning light against a dim terracotta wall"),
 ("loom", "detail", "Medium shot of a large wooden loom holding a half-woven textile in saffron, terracotta and cream patterns, morning light"),
 ("lattice", "sym abstract", "Wide shot of geometric lattice shadows from a carved screen falling across a terracotta floor and a still pool"),
]
C["055-i-keep-me"] = {"base": "world-test", "steps": [
 "the centre picture is now seen through a rounded terracotta doorway, its thick smooth adobe walls warm in the morning light",
 "the doorway opens off a quiet inner courtyard with pale silk panels hanging and a palm casting soft shadows on the walls",
 "the courtyard sits at the heart of a monumental Sahelian mud-brick palace with rounded towers and palm-wood beams, seen from above",
 "the palace stands in a small terracotta town of domes and towers surrounded by palm groves in soft morning haze",
 "seen from high above, the town is a warm cluster at the centre of a vast circular oasis of palms in a pale desert"]}

P["06-more-than-before"] = [
 ("ring-portal", "hero", "Wide shot of the colossal upright golden ring standing on blinding white dunes under a cobalt sky, a figure walking toward it, the gold catching hard sunlight"),
 ("flamingos", "sky detail", "Wide shot of a flock of coral-pink flamingos flying low over a turquoise salt lake, their reflections below, a white shore, cobalt sky"),
 ("emerald-banners", "detail", "Low-angle wide shot of tall emerald-green silk banners rippling against a deep cobalt sky in hard noon sunlight"),
 ("white-dunes", "wide sym", "Extreme wide symmetrical shot of pure white gypsum dunes under a cobalt sky, sharp shadows"),
 ("lake-aerial", "sym abstract", "Aerial view of a turquoise salt lake with white salt patterns and a flock of pink flamingos forming a curve"),
 ("two-walkers", "figure", "Wide shot of two tiny robed figures in white walking across the blinding white dunes, their short noon shadows beneath them, cobalt sky"),
 ("ring-flat", "sym", "Top-down aerial view of the golden ring lying flat on white sand like a giant circle, the shadows of two figures at its edge"),
 ("mirage", "wide", "Extreme wide shot of a shimmering heat mirage over the white desert horizon, the golden ring floating in it"),
 ("emerald-macro", "abstract", "Close-up of emerald silk rippling in hot wind against a cobalt sky, sunlight glinting on its folds"),
 ("ring-sculpture", "hero", "Wide shot of a colossal smooth white abstract sculpture of interlocking rings standing on the dunes, cobalt sky, hard light"),
 ("mineral-pools", "abstract", "Wide shot of the white salt shore of the turquoise lake with coral-pink mineral pools in geometric shapes, hard noon light"),
 ("dancers-white", "figure", "Wide shot of dancer silhouettes in flowing white and emerald robes leaping on the white dunes under a cobalt sky"),
 ("zenith", "sky sym", "Low-angle shot looking straight up at the blazing noon sun in a cobalt sky, framed by the golden ring above"),
 ("oasis-noon", "wide", "Wide shot of a cluster of emerald palms around a turquoise pool in the white desert, hard noon light, sharp shadows"),
 ("gypsum-macro", "abstract", "Macro shot of white gypsum crystals glittering in hard sunlight with turquoise reflections"),
 ("flamingo-mirror", "detail", "Medium shot of a single coral-pink flamingo standing in turquoise shallows, perfectly mirrored, a white background"),
 ("banner-avenue", "sym wide", "Extreme wide symmetrical shot of an avenue of tall emerald banners leading across the white dunes to the golden ring"),
]
C["06-more-than-before"] = {"base": "world-test", "steps": [
 "the centre picture is now seen through a perfectly round opening in a smooth white gypsum wall blazing in the noon sun",
 "the white wall is part of a round white courtyard open to a deep cobalt sky, emerald silk hanging from its rim",
 "the round courtyard is a white building standing alone on blinding white dunes, a turquoise lake beyond",
 "the white dunes surround a vast turquoise salt lake with pink flamingos, seen from high above in hard noon light",
 "seen from very high above, the turquoise lake is a perfect circle in an endless white desert under a cobalt sky"]}

P["07-what-a-life"] = [
 ("sun-acacia", "sky hero", "Extreme wide shot of a gigantic setting sun sinking behind a lone flat-topped acacia on the savanna, the sky molten gold and crimson"),
 ("dancers-fire", "figure hero", "Wide shot of dancer silhouettes leaping around a tall bonfire at dusk, sparks spiralling up into a deep plum sky"),
 ("masks-fire", "detail hero", "Medium shot of colossal bronze ceremonial masks standing at the edge of the firelight, flames reflected in their polished surfaces"),
 ("embers", "abstract", "Close-up of glowing embers and sparks rising and swirling into a dark plum sky"),
 ("elephants", "wide figure", "Extreme wide shot of a herd of elephants walking in silhouette across the savanna against a crimson and gold sunset"),
 ("grass-gold", "abstract detail", "Close-up of tall savanna grass glowing molten gold in the last sunlight, seed heads backlit"),
 ("drummers", "figure", "Wide shot of seated drummers in a ring around the fire, their silhouettes rim-lit orange, drums glowing"),
 ("aerial-ring", "sym", "Aerial view of the savanna at dusk, the bonfire a bright point at the centre of a ring of dancers, long shadows"),
 ("crimson-silk", "abstract", "Medium wide shot of a long crimson silk cloth flying through the warm dusk air above the dancers, lit by firelight"),
 ("rock-figure", "figure hero", "Wide shot of a rocky outcrop on the savanna silhouetted against a huge orange sun, a lone figure standing on top"),
 ("dust-dance", "figure abstract", "Wide shot of golden dust kicked up by dancers hanging in the low sunlight, silhouettes moving within it"),
 ("flames", "abstract", "Close-up of the flames of the bonfire licking upward, deep orange and gold, sparks flying"),
 ("giraffes", "wide", "Extreme wide shot of two giraffes in silhouette crossing in front of the enormous setting sun"),
 ("lanterns", "figure", "Wide shot of strings of warm lanterns hanging between poles over a gathering of silhouettes dancing under the first stars"),
 ("stars-glow", "sky wide", "Extreme wide shot of a night sky full of stars above the savanna, the glow of the bonfire on the horizon, sparks rising"),
 ("mask-close", "detail", "Close-up of a polished bronze ceremonial mask with closed eyes, firelight flickering across its surface"),
 ("plum-dusk", "wide sky", "Extreme wide shot of the savanna just after sunset, the sky deep plum and crimson, acacia silhouettes and the first evening star"),
 ("fire-ring", "sym", "Top-down aerial view of a perfect ring of small fires on dark savanna ground with dancers moving between them"),
 ("drum-hands", "detail", "Close-up of hands striking a large drum skin in firelight, motion blur, sparks in the air"),
]
C["07-what-a-life"] = {"base": "world-test", "steps": [
 "the centre picture is now seen through a round opening in a carved wooden ceremonial screen, its edges glowing in firelight and sunset",
 "the carved screen stands at the entrance of a round thatched pavilion where silhouettes sit around a glowing hearth",
 "the round pavilion stands on a rise of the savanna at golden hour, acacia silhouettes and herds far away",
 "the savanna stretches to the horizon under a gigantic setting sun, the sky molten gold and crimson",
 "seen from high above the clouds at sunset, the savanna glows gold far below, the sun a huge disc on the curve of the horizon"]}

for slug, rows in P.items():
    spec = [{"plate": "world-test", "tags": ["wide", "hero"]}] + [
        {"plate": k, "tags": tags.split(), "prompt": pr} for k, tags, pr in rows]
    (T / "plates" / f"{slug}.json").write_text(json.dumps(spec, indent=1, ensure_ascii=False) + "\n")
    (T / "chains" / f"{slug}.json").write_text(json.dumps(C[slug], indent=1, ensure_ascii=False) + "\n")
    print(slug, len(spec), "plates,", len(C[slug]["steps"]), "chain steps")
