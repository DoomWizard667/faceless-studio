from __future__ import annotations

import json
import random
import re
from dataclasses import dataclass

from .config import MJ_STYLE_PRESETS, env
from .llm import llm_chat, resolve_llm

GENRES = ["horreur", "revanche", "mystere", "malaise", "in_this_town"]

LLM_SYSTEM_PROMPT = (
    "Tu es un auteur d'histoires courtes virales pour TikTok et YouTube Shorts. "
    "Tu écris en français, à la première personne, ton crépusculaire et nerveux. "
    "Structure imposée : une phrase d'accroche choc immédiate, une tension croissante "
    "avec des détails concrets, une chute surprenante ou inquiétante en dernière phrase. "
    "Interdits : clichés, longues descriptions, morale finale. "
    "Phrases courtes. 140 à 200 mots. Réponds uniquement avec l'histoire, sans titre ni commentaire."
)

HOOK_TEMPLATES = [
    "Ce qui s'est passé {quand} m'a empêché de dormir pour toujours.",
    "Je n'aurais jamais dû {action}.",
    "Personne ne me croit quand je raconte ce que j'ai vu {quand}.",
    "Il y a une seule règle {lieu} : ne jamais {action}.",
    "Le pire n'est pas ce qui s'est passé {quand}. C'est ce qui s'est passé après.",
]

BEAT_TEMPLATES = {
    "horreur": [
        "Tout a commencé {quand}, {lieu}. Rien ne laissait présager ce qui allait suivre.",
        "Au début, j'ai cru à une erreur. Puis les détails se sont mis à s'accumuler.",
        "Chaque nuit, la même chose se reproduisait, à quelques minutes près.",
        "Le soir où j'ai décidé de vérifier par moi-même, la maison était silencieuse.",
        "J'ai trouvé quelque chose qui n'aurait jamais dû exister. Et ça m'avait laissé un mot.",
        "Depuis ce jour, la porte reste fermée. Et je ne pose plus jamais de questions.",
    ],
    "revanche": [
        "Mon patron m'a humilié devant toute l'équipe. Il pensait que je me tairais.",
        "Il ignorait une chose : j'étais là depuis le premier jour. Je connaissais tout.",
        "J'ai rassemblé les preuves une par une, sans rien lui montrer.",
        "Le jour de la réunion, j'ai attendu mon moment. Puis j'ai déposé le dossier sur la table.",
        "Le silence dans la salle durait encore. Et son visage disait déjà tout.",
        "Aujourd'hui, c'est lui qui regarde les offres d'emploi. Moi, je dors enfin tranquille.",
    ],
    "mystere": [
        "Ce colis est arrivé sans expéditeur. Destination : mon adresse exacte.",
        "À l'intérieur, une photo de ma maison. Prise depuis l'intérieur.",
        "J'ai vérifié les caméras. Rien. Aucune trace, aucun mouvement.",
        "La seconde enveloppe est arrivée une semaine plus tard. Sans un mot.",
        "Il n'y avait qu'une phrase à l'intérieur. Et elle datait d'hier.",
        "La police dit d'ignorer les lettres. Mais la troisième photo, c'était ma chambre.",
    ],
    "malaise": [
        "Le nouvel employé était irréprochable. Trop irréprochable, en fait.",
        "Il connaissait les habitudes de tout le monde. Même celles qu'on ne raconte pas.",
        "Un jour, il a cité mes mots exacts d'une conversation privée.",
        "J'ai commencé à garder mes distances. Il a remarqué. Comme toujours.",
        "Son bureau a été vidé un matin. Le badge de la porte disait qu'il n'avait jamais existé.",
        "Mais hier soir, quelqu'un a glissé un mot dans ma boîte. Une signature que je connais trop bien.",
    ],
}

LONG_BEATS = {
    "horreur": [
        "Hier, j'ai retrouvé une trace de pas {lieu}, une taille en dessous de la mienne.",
        "Cette nuit, la même porte que j'avais fermée à clé était grande ouverte. Encore.",
        "Et ce soir, en rentrant, quelque chose a cliqué derrière moi. Un verrou que je n'ai jamais installé.",
    ],
    "revanche": [
        "Chaque document que je récoltais racontait une version différente de la vérité.",
        "Il a fini par comprendre. Mais ce jour-là, il était déjà trop tard pour reculer.",
        "Ce matin-là, son bureau était vide. Sauf la lettre de démission, signée de ma main.",
    ],
    "mystere": [
        "J'ai demandé de l'aide autour de moi. Plus personne ne voulait en parler.",
        "Le dernier colis ne contenait qu'un miroir. Et mon reflet n'était pas le mien.",
        "Hier, la police est repartie avec mes photos. Et l'adresse d'une maison que je ne connais pas.",
    ],
    "malaise": [
        "J'ai vérifié les registres. Son nom n'apparaissait nulle part, nulle part du tout.",
        "Ce matin, sa voiture était revenue sur le parking. Avec son manteau sur le siège.",
        "Et son écran de veille affichait notre open space. Filmé pendant la nuit, depuis mon bureau.",
    ],
}

ENDINGS = [
    "Et je n'ai plus jamais reparlé de cette histoire. Jusqu'à aujourd'hui.",
    "Ce que j'ai compris ensuite a tout changé. Tout.",
]

# --- Format viral "Dans cette ville" (roblox story / in this town) ---
# Structure mesurée sur les reels viraux du format : règle énoncée comme
# normale → petit exemple chiffré → exemple énorme → "Sauf moi." → ami nommé
# → deux signes qui montent → chute qui explique le détail planté →
# dernière phrase qui invite au commentaire.

IN_TOWN_SYSTEM_PROMPT = (
    "Tu écris des histoires virales au format 'Dans cette ville' pour TikTok. "
    "Structure obligatoire : 1) une règle absurde énoncée comme normale "
    "('Dans cette ville, ...') ; 2) un petit exemple avec un chiffre précis ; "
    "3) un exemple énorme ; 4) la phrase 'Sauf moi.' seule sur sa ligne ; "
    "5) un ami nommé qui complique tout ; 6) deux signes inquiétants qui "
    "s'intensifient ; 7) la chute qui explique un détail planté plus tôt ; "
    "8) une dernière phrase qui invite les commentaires. "
    "Français, première personne, phrases courtes, 120 à 170 mots. "
    "Réponds uniquement avec l'histoire, sans titre ni commentaire."
)

IN_TOWN_STORIES = [
    {
        "rule": "Dans cette ville, tout le monde doit rendre son parapluie avant le coucher du soleil.",
        "small": "Lundi, M. Almeida a rendu le sien avec 4 minutes d'avance. On lui a serré la main.",
        "huge": "Vendredi, une femme a couru 3 rues sous l'orage pour le déposer à temps. Personne n'a applaudi. On ne félicite pas ceux qui ont failli être en retard.",
        "friend": "Léa, ma voisine du 3e, m'a prêté le sien un soir de pluie. Je ne l'ai pas rendu.",
        "test1": "Le lendemain, une enveloppe grise dans ma boîte. Mon adresse, écrite à la main, sans expéditeur.",
        "test2": "Le surlendemain, le parapluie de Léa était accroché à ma porte. Sec. Personne n'avait pris l'escalier.",
        "twist": "J'ai compris en relisant l'enveloppe : la date était celle du lendemain. La ville ne punissait pas les retardataires. Elle écrivait à l'avance.",
        "closer": "Si vous avez déjà reçu une enveloppe grise, dites-le en commentaire. Et datez-la.",
    },
    {
        "rule": "Dans cette ville, il est interdit de compter les fenêtres du bâtiment de la mairie.",
        "small": "Un enfant en a compté 12 en traversant. Sa mère lui a couvert les yeux avant la 13e.",
        "huge": "Un touriste en a photographié tout un côté. Sa carte mémoire était vide avant qu'il quitte la place.",
        "friend": "Karim, mon coéquipier, a parié qu'il pourrait les compter de mémoire. Il a tenu 2 jours.",
        "test1": "Le 3e soir, il a récité un chiffre dans son sommeil. Un chiffre à 5 zéros.",
        "test2": "Le 4e matin, la mairie affichait un avis de travaux. Aucun échafaudage n'est jamais monté.",
        "twist": "J'ai compris quand Karim a récité le chiffre une seconde fois, identique au premier. Le bâtiment ne défendait pas son nombre. Il le vérifiait.",
        "closer": "Comptez les fenêtres de votre propre mairie. Et dites en commentaire si quelqu'un vous a regardé le faire.",
    },
    {
        "rule": "Dans cette ville, le dernier bus ne s'arrête que pour ceux qui ne regardent pas par la fenêtre.",
        "small": "Ma coloc a baissé les yeux 1 minute entière. Le bus s'est arrêté pour elle, à 2 rues du panneau.",
        "huge": "Un homme a filmé l'arrêt par la fenêtre. Le bus a continué. Puis la vidéo aussi a continué, toute seule, chez lui.",
        "friend": "Nora, qui ne jure que par la logique, a voulu tester les deux méthodes la même nuit.",
        "test1": "Elle est rentrée par les deux portes à 20 minutes d'intervalle. Le deuxième billet était déjà composté.",
        "test2": "Sur le deuxième billet, l'heure était celle de son départ. Pas celle de son arrivée.",
        "twist": "J'ai compris en comparant les deux tickets : le bus ne choisit pas ses passagers. Il choisit celui des deux qui ne regarde pas. L'autre termine le trajet.",
        "closer": "Ce soir, dans votre bus, ne regardez pas par la fenêtre. Et dites-moi qui est monté.",
    },
    {
        "rule": "Dans cette ville, chaque habitant reçoit un mot par jour. Un seul. Et il faut l'utiliser.",
        "small": "Le boulanger a dit 'suffit' 1 fois ce matin. Sa file était vide en 10 secondes.",
        "huge": "Le maire a gardé le sien 3 mois. Le jour où il l'a dit, 400 personnes se sont retournées en même temps.",
        "friend": "Théo, mon frère, économise les siens dans un carnet. Il en a 41 d'avance.",
        "test1": "Hier, son carnet était ouvert à une page déjà écrite. De son écriture. De demain.",
        "test2": "Ce matin, le mot qu'il n'avait pas encore dépensé était prononcé à la radio. Sa voix.",
        "twist": "J'ai compris en fermant le carnet : les mots ne sont pas distribués chaque jour. Ils reviennent. Toujours vers celui qui n'a pas su les garder.",
        "closer": "Si vous vous souvenez du mot que vous avez dépensé aujourd'hui, écrivez-le en commentaire. Vérifiez-le demain.",
    },
    {
        "rule": "Dans cette ville, chaque mensonge vous rend un peu plus transparent.",
        "small": "Le jardinier a nié avoir piétiné les fleurs. Ses mains ont blêmi pendant 2 secondes.",
        "huge": "M. Rossi a menti sur son âge pendant 20 ans. Sa fille apprenait son prénom à ses profs.",
        "friend": "Nina, ma meilleure amie, n'a jamais menti. À personne. Elle est la seule qu'on voit de loin la nuit.",
        "test1": "Mardi, j'ai dit que j'avais révisé. Au miroir, mon cou a disparu jusqu'à 22h pile.",
        "test2": "Hier, j'ai affronté le prof avec la vérité. Il m'a regardé dans les yeux et il a reculé.",
        "twist": "J'ai compris en regardant la photo de classe : les adultes ne disparaissent pas à cause des mensonges. Ils disparaissent parce qu'on a arrêté de les regarder. La ville entière est devenue pâle le jour où les écrans ont remplacé les visages.",
        "closer": "Ce soir, regardez quelqu'un 10 secondes sans écran. S'il vous regarde aussi, dites-le en commentaire.",
        "extras": [
            "Vendredi, j'ai croisé M. Rossi en pleine rue. Personne n'a levé les yeux. Il a traversé la foule comme un souffle.",
            "La nuit, la ville compte ses habitants. Cette semaine, ils m'ont cherché 40 minutes. J'étais devant tout le monde.",
            "Cette nuit, Nina a frappé à ma fenêtre. Au 4e étage. Sans escalier. Et je la voyais à peine.",
        ],
    },
]

IN_TOWN_EXTRA_BEATS = [
    "La semaine suivante, j'ai compté : 9 enveloppes identiques sont passées de porte en porte, toujours vers le haut de la rue.",
    "J'ai suivi l'une d'elles à distance. Elle s'est arrêtée devant la mairie. Personne n'en est sorti.",
    "Cette nuit, la même chose a frappé 3 fois à ma fenêtre. Au 4e étage. Sans escalier.",
    "Mardi, toute la rue était dehors à 6h du matin. Personne ne se parlait. Tout le monde regardait la même maison.",
    "Le lendemain, les affiches de la ville étaient toutes tournées contre les murs. Les 400. Sauf une.",
    "Un soir, j'ai vu le facteur s'arrêter devant chez nous. Il a posé une enveloppe. Puis il a attendu que je la prenne.",
    "Chaque nuit, le même rêve : la rue, exactement la même. Sauf que les fenêtres sont allumées dans un ordre différent.",
    "Hier, j'ai demandé à ma mère ce qu'elle faisait à 3h du matin. Elle a dit : de la même chose que toi. Nous ne faisons rien.",
]

# '1min' cible maintenant 90-110 s (duree mesuree des reels viraux de la niche)
IN_TOWN_1MIN_EXTRAS = 5


def _in_town_story(topic: str, genre: str, rng: random.Random, length: str = "court") -> Story:
    data = dict(rng.choice(IN_TOWN_STORIES))
    if length == "1min":
        # pool d'extraits : ceux de l'histoire si dispo, completes par le pool commun
        own = list(data.get("extras", []))
        common = [b for b in IN_TOWN_EXTRA_BEATS if b not in own]
        pool = own + common
        extras = rng.sample(pool, min(IN_TOWN_1MIN_EXTRAS, len(pool)))
        base = [data["rule"], data["small"], data["huge"], "Sauf moi.", data["friend"],
                data["test1"], data["test2"]] + extras + [data["twist"], data["closer"]]
    else:
        base = [data["rule"], data["small"], data["huge"], "Sauf moi.", data["friend"],
                data["test1"], data["test2"], data["twist"], data["closer"]]
    label = topic if len(topic) <= 60 else topic[:57] + "..."
    return Story(topic=topic, genre=genre, title=label, sentences=base)

WHEN = [
    "il y a exactement un mois",
    "l'automne dernier",
    "la semaine de mon anniversaire",
    "la nuit du 13",
    "le jour où j'ai emménagé",
]
PLACE = [
    "dans mon immeuble",
    "au fond de la campagne",
    "à trois rues de chez moi",
    "dans la maison familiale",
    "au sous-sol du bureau",
]
ACTION = [
    "ouvrir cette porte",
    "regarder sous le lit",
    "répondre à ce message",
    "descendre au sous-sol",
    "débrancher cette caméra",
]


@dataclass
class Story:
    topic: str
    genre: str
    title: str
    sentences: list

    @property
    def hook(self) -> str:
        return self.sentences[0] if self.sentences else ""

    @property
    def text(self) -> str:
        return " ".join(self.sentences)

    def mj_prompts(self, style: str = "dark_cinematic") -> list:
        base = MJ_STYLE_PRESETS.get(style, MJ_STYLE_PRESETS["dark_cinematic"])
        prompts = []
        for i, sentence in enumerate(self.sentences):
            excerpt = sentence.strip().strip(".")
            if len(excerpt) > 90:
                excerpt = excerpt[:90].rsplit(" ", 1)[0]
            prompts.append(f"{i + 1}. {base} -- {excerpt} --ar 9:16 --style raw --v 7")
        return prompts

    def to_json(self) -> str:
        return json.dumps(
            {
                "topic": self.topic,
                "genre": self.genre,
                "title": self.title,
                "sentences": self.sentences,
                "text": self.text,
                "midjourney_prompts": self.mj_prompts(),
            },
            ensure_ascii=False,
            indent=2,
        )


def _sentences_from_text(text: str) -> list:
    parts = re.split(r"(?<=[.!?…])\s+", text.strip())
    return [p.strip() for p in parts if p.strip()]


def _offline_story(topic: str, genre: str, rng: random.Random, length: str = "court") -> Story:
    when = rng.choice(WHEN)
    place = rng.choice(PLACE)
    action = rng.choice(ACTION)
    hook = rng.choice(HOOK_TEMPLATES).format(quand=when, action=action, lieu=place)
    beats = list(BEAT_TEMPLATES[genre])
    if length == "1min":
        beats = beats + list(LONG_BEATS.get(genre, []))
    rng.shuffle(beats)
    count = len(beats) if length == "1min" else 4
    mid = [b.format(quand=when, lieu=place) for b in beats[:count]]
    ending = rng.choice(ENDINGS)
    topic_label = topic if len(topic) <= 60 else topic[:57] + "..."
    sentences = [hook] + mid + [ending]
    return Story(topic=topic, genre=genre, title=topic_label, sentences=sentences)


def generate_story(topic: str, genre: str = "horreur", use_llm: bool = False, seed: int | None = None, length: str = "court") -> Story:
    genre = genre if genre in GENRES else "horreur"
    rng = random.Random(seed)
    if use_llm:
        base_url, api_key, model = resolve_llm()
        if api_key:
            system = IN_TOWN_SYSTEM_PROMPT if genre == "in_this_town" else LLM_SYSTEM_PROMPT
            try:
                response = llm_chat(
                    [
                        {"role": "system", "content": system},
                        {"role": "user", "content": f"Sujet de l'histoire : {topic}"},
                    ],
                    base_url=base_url,
                    api_key=api_key,
                    model=model,
                )
                sentences = _sentences_from_text(response)
                if len(sentences) >= 3:
                    return Story(topic=topic, genre=genre, title=topic[:60], sentences=sentences)
            except Exception as exc:
                print(f"⚠️  LLM injoignable ({exc}) — histoire générée hors-ligne")
        elif not base_url.startswith("http://localhost") and not base_url.startswith("http://127.0.0.1"):
            print("⚠️  Aucune clé LLM configurée — histoire générée hors-ligne (voir llmsetup)")
    if genre == "in_this_town":
        return _in_town_story(topic, genre, rng, length=length)
    return _offline_story(topic, genre, rng, length=length)
