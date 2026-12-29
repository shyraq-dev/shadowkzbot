"""
ShadowKZ Bot - Database Models, Roles & Game Schema
Рөлдер, түн фазасының реттілігі, жеңіс шарттары және SQLite схемасы
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Optional

from config import calculate_team_counts

# Команда атаулары
TEAMS: dict[str, str] = {
    "peaceful": "Бейбіт тұрғындар",
    "shadow": "Көлеңкелі топ",
    "neutral": "Бейтарап рөлдер",
}

# Түнгі әрекеттердің орындалу реті (1 -> 6)
NIGHT_ORDER: tuple[str, ...] = (
    "block",        # 1. Түнгі көбелек, Сиқыршы (блоктау)
    "protect",      # 2. Оққағар, Емші (қорғау / емдеу)
    "attack",       # 3. Бас жендет, Қаныпезер, Мерген (шабуыл)
    "investigate",  # 4. Тергеуші, Тілші, Сиқыршы (жорамал), Кезбе
    "retaliate",    # 5. Кекшіл, Мерген қателік салдары
    "succession",   # 6. Бас жендет -> Жендет, Тергеуші -> Кіші тергеуші
)


@dataclass(frozen=True)
class RoleDefinition:
    """Бір рөлдің толық метадеректері"""
    key: str
    team: str
    name_kk: str
    emoji: str
    description_kk: str
    night_priority: int = 0  # 0=пассивті/жоқ, 1=блок, 2=қорғау, 3=шабуыл, 4=тексеру
    active_at_night: bool = False
    is_killer: bool = False

    @property
    def label(self) -> str:
        return f"{self.emoji} {self.name_kk}"


ROLE_INFO: dict[str, RoleDefinition] = {
    # Бейбіт тұрғындар (9 рөл)
    "detective": RoleDefinition(
        key="detective",
        team="peaceful",
        name_kk="Тергеуші",
        emoji="🕵",
        description_kk=(
            "Қаланың ең маңызды тұлғаларының бірі. Түнде жасырынып жүрген "
            "күдіктілерді тексеріп, қай командаға жататынын анықтайды."
        ),
        night_priority=4,
        active_at_night=True,
    ),
    "junior_detective": RoleDefinition(
        key="junior_detective",
        team="peaceful",
        name_kk="Кіші тергеуші",
        emoji="👮",
        description_kk=(
            "Тергеушінің сенімді серігі. Егер Тергеуші ойыннан шықса, "
            "автоматты түрде оның орнын басып, міндетін жалғастырады."
        ),
    ),
    "doctor": RoleDefinition(
        key="doctor",
        team="peaceful",
        name_kk="Емші",
        emoji="🩺",
        description_kk=(
            "Түнде бір ойыншыны емдеп, зиянды шабуылдан сақтайды. "
            "Өз өміріне тек бір рет қана араша бола алады."
        ),
        night_priority=2,
        active_at_night=True,
    ),
    "butterfly": RoleDefinition(
        key="butterfly",
        team="peaceful",
        name_kk="Түнгі көбелек",
        emoji="🦋",
        description_kk=(
            "Түнде бір ойыншының әрекетіне тосқауыл қояды. "
            "Таңдалған ойыншының сол түнгі әрекеті орындалмайды."
        ),
        night_priority=1,
        active_at_night=True,
    ),
    "wanderer": RoleDefinition(
        key="wanderer",
        team="peaceful",
        name_kk="Кезбе",
        emoji="🚶",
        description_kk=(
            "Түнде қала ішінде кезіп жүріп, болған оқиғалар туралы жанама "
            "дерек жинайды және күндізгі талқылауда бағыт береді."
        ),
        night_priority=4,
    ),
    "lucky": RoleDefinition(
        key="lucky",
        team="peaceful",
        name_kk="Сәттібек",
        emoji="🍀",
        description_kk=(
            "Жолы болғыш кейіпкер. Түнде оған бағытталған шабуыл "
            "50% ықтималдықпен іске аспай қалады."
        ),
    ),
    "vengeful": RoleDefinition(
        key="vengeful",
        team="peaceful",
        name_kk="Кекшіл",
        emoji="🔥",
        description_kk=(
            "Әділетсіздікке төзбейтін кейіпкер. Оны өлтірген жағдайда "
            "шабуылдаушылардың (немесе дауыс бергендердің) бірін бірге ала кетеді."
        ),
    ),
    "sniper": RoleDefinition(
        key="sniper",
        team="peaceful",
        name_kk="Мерген",
        emoji="🎯",
        description_kk=(
            "Түнде бір ойыншыны нысанаға алып, жоя алады. "
            "Егер қателесіп бейбіт тұрғынды атса, өзі де ойыннан шығады."
        ),
        night_priority=3,
        active_at_night=True,
    ),
    "citizen": RoleDefinition(
        key="citizen",
        team="peaceful",
        name_kk="Бейбіт тұрғын",
        emoji="👤",
        description_kk=(
            "Түнде әрекет жасамайды, бірақ күндізгі талқылау мен дауыс беру "
            "арқылы көлеңкелі топты әшкерелеуге көмектеседі."
        ),
    ),
    # Көлеңкелі топ (3 рөл)
    "boss": RoleDefinition(
        key="boss",
        team="shadow",
        name_kk="Бас жендет",
        emoji="🕴",
        description_kk=(
            "Қылмыстық топтың көшбасшысы. Түнде топтың шабуыл нысанасын "
            "таңдайды. Ол жойылса, қалған Жендеттердің бірі орнын басады."
        ),
        night_priority=3,
        active_at_night=True,
        is_killer=True,
    ),
    "henchman": RoleDefinition(
        key="henchman",
        team="shadow",
        name_kk="Жендет",
        emoji="🗡",
        description_kk=(
            "Қылмыстық топтың орындаушысы. Бас жендет ойыннан шықса, "
            "автоматты түрде жаңа Бас жендет болады."
        ),
    ),
    "journalist": RoleDefinition(
        key="journalist",
        team="shadow",
        name_kk="Тілші",
        emoji="📰",
        description_kk=(
            "Көлеңкелі топтың ақпаратшысы. Түнде бір ойыншының нақты рөлін "
            "біліп, топтың пайдасына қолданады."
        ),
        night_priority=4,
        active_at_night=True,
    ),
    # Бейтарап рөлдер (4 рөл)
    "bodyguard": RoleDefinition(
        key="bodyguard",
        team="neutral",
        name_kk="Оққағар",
        emoji="🛡",
        description_kk=(
            "Түнде бір ойыншыны шабуылдан қорғайды. Кемінде бір рет "
            "сәтті қорғап қалса, жеке мақсатын орындайды."
        ),
        night_priority=2,
        active_at_night=True,
    ),
    "gossip": RoleDefinition(
        key="gossip",
        team="neutral",
        name_kk="Сөзуар",
        emoji="🗣",
        description_kk=(
            "Өз мүддесін ғана ойлайтын бейтарап кейіпкер. Күндіз өсек "
            "таратады; ойын соңына дейін тірі қалса, жеке жеңіске жетеді."
        ),
    ),
    "killer": RoleDefinition(
        key="killer",
        team="neutral",
        name_kk="Қаныпезер",
        emoji="🩸",
        description_kk=(
            "Өз ережесімен ойнайтын жалғыз аңшы. Түнде бір ойыншыны жояды. "
            "Басқа қауіптер жойылып, соңында 1v1 немесе жалғыз қалса жеңеді."
        ),
        night_priority=3,
        active_at_night=True,
        is_killer=True,
    ),
    "wizard": RoleDefinition(
        key="wizard",
        team="neutral",
        name_kk="Сиқыршы",
        emoji="✨",
        description_kk=(
            "Тылсым күшке ие бейтарап кейіпкер. Түнде біреуді блоктайды "
            "немесе түнгі оқиғаға жорамал жасайды; тірі қалса жеке жеңіске жетеді."
        ),
        night_priority=1,
        active_at_night=True,
    ),
}

# README құжатындағы үлгімен үйлесімді сөздік
ROLES: dict[str, dict[str, str]] = {
    team: {
        role.key: role.label
        for role in ROLE_INFO.values()
        if role.team == team
    }
    for team in TEAMS
}

# Арнайы рөлдердің қосылу кезегі (бекітілген 4–30 прогрессиясы)
_SPECIAL_PEACEFUL_UNLOCK: tuple[tuple[int, str], ...] = (
    (5, "doctor"),
    (7, "lucky"),
    (8, "detective"),
    (8, "wanderer"),
    (10, "vengeful"),
    (12, "butterfly"),
    (13, "junior_detective"),
    (15, "sniper"),
)

_NEUTRAL_UNLOCK: tuple[tuple[int, str], ...] = (
    (17, "bodyguard"),
    (20, "gossip"),
    (23, "killer"),
    (26, "wizard"),
)


def build_role_counts(player_count: int) -> dict[str, int]:
    """
    Ойыншылар санына (4–30) сәйкес әр рөлдің нақты санын қайтарады.

    - Көлеңкелі топ: n // 3 (16-дан бастап 1 Тілші қосылады, қалғаны Жендет)
    - Бейтарап: 17: Оққағар, 20: Сөзуар, 23: Қаныпезер, 26: Сиқыршы
    - Бейбіт тұрғындар: қалғаны (арнайы рөлдер + Бейбіт тұрғын)
    """
    counts = calculate_team_counts(player_count)
    result: dict[str, int] = {}

    # Көлеңкелі топ
    shadow_total = counts["shadow"]
    result["boss"] = 1
    remaining_shadow = shadow_total - 1
    if player_count >= 16 and remaining_shadow > 0:
        result["journalist"] = 1
        remaining_shadow -= 1
    if remaining_shadow > 0:
        result["henchman"] = remaining_shadow

    # Бейтарап рөлдер
    neutral_added = 0
    for min_players, role_key in _NEUTRAL_UNLOCK:
        if player_count >= min_players and neutral_added < counts["neutral"]:
            result[role_key] = 1
            neutral_added += 1

    # Бейбіт тұрғындар
    peaceful_total = counts["peaceful"]
    peaceful_special = 0
    for min_players, role_key in _SPECIAL_PEACEFUL_UNLOCK:
        if player_count >= min_players:
            result[role_key] = 1
            peaceful_special += 1
    citizens = peaceful_total - peaceful_special
    if citizens < 0:
        raise ValueError(f"{player_count} ойыншы үшін бейбіт рөлдер балансы бұзылды!")
    if citizens > 0:
        result["citizen"] = citizens

    return result


def build_role_pool(player_count: int) -> list[str]:
    """Араластыруға дайын рөлдер тізімін қайтарады."""
    pool: list[str] = []
    for role_key, count in build_role_counts(player_count).items():
        pool.extend([role_key] * count)
    return pool


def check_winner(alive_players: Iterable[Mapping[str, Any]]) -> Optional[str]:
    """
    Негізгі жеңімпазды тексеру.

    Қайтаратын мәндер:
      - 'draw': барлық ойыншы өлген
      - 'peaceful': көлеңкелі топ пен Қаныпезер жойылған
      - 'killer': Қаныпезер жалғыз немесе 1v1 қалған (көлеңкелі топ жоқ)
      - 'shadow': көлеңкелі топ теңесті/басым түсті
      - None: ойын жалғасады
    """
    shadow = 0
    killer = 0
    total = 0

    for player in alive_players:
        total += 1
        team = player.get("team")
        role = player.get("role")
        if team == "shadow":
            shadow += 1
        elif role == "killer":
            killer += 1

    if total == 0:
        return "draw"
    if shadow == 0 and killer == 0:
        return "peaceful"
    if killer == 1 and shadow == 0 and total <= 2:
        return "killer"

    non_shadow = total - shadow
    if shadow > 0 and killer == 0 and shadow >= non_shadow:
        return "shadow"
    if shadow > 0 and killer == 1 and shadow > non_shadow:
        return "shadow"
    return None


def get_bonus_winners(all_players: Iterable[Mapping[str, Any]]) -> list[int]:
    """
    Негізгі ойын аяқталғанда жеке мақсатын орындаған бейтарап ойыншылардың user_id тізімі:
      - Оққағар: кемінде 1 рет сәтті қорғап қалған
      - Сөзуар, Сиқыршы: ойын соңына дейін тірі қалған
    """
    winners: list[int] = []
    for player in all_players:
        role = player.get("role")
        is_alive = bool(player.get("is_alive"))
        saved_count = int(player.get("saved_count", 0))
        if role == "bodyguard" and saved_count > 0:
            winners.append(int(player["user_id"]))
        elif role in {"gossip", "wizard"} and is_alive:
            winners.append(int(player["user_id"]))
    return winners


# SQLite дерекқор схемасы (12 кесте)
SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    full_name TEXT NOT NULL,
    coins INTEGER NOT NULL DEFAULT 0 CHECK (coins >= 0),
    diamonds INTEGER NOT NULL DEFAULT 0 CHECK (diamonds >= 0),
    rating INTEGER NOT NULL DEFAULT 0,
    games_played INTEGER NOT NULL DEFAULT 0,
    games_won INTEGER NOT NULL DEFAULT 0,
    win_streak INTEGER NOT NULL DEFAULT 0,
    best_streak INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS groups (
    chat_id INTEGER PRIMARY KEY,
    title TEXT NOT NULL DEFAULT '',
    language TEXT NOT NULL DEFAULT 'kk',
    registration_time INTEGER NOT NULL DEFAULT 60,
    night_time INTEGER NOT NULL DEFAULT 60,
    discussion_time INTEGER NOT NULL DEFAULT 60,
    voting_time INTEGER NOT NULL DEFAULT 45,
    silent_mode INTEGER NOT NULL DEFAULT 0 CHECK (silent_mode IN (0, 1)),
    neutral_bonus_win INTEGER NOT NULL DEFAULT 1 CHECK (neutral_bonus_win IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS games (
    game_id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'registration'
        CHECK (status IN ('registration', 'night', 'discussion', 'voting', 'finished', 'cancelled')),
    day_number INTEGER NOT NULL DEFAULT 0,
    winner_team TEXT CHECK (winner_team IN ('peaceful', 'shadow', 'killer', 'draw') OR winner_team IS NULL),
    started_at TEXT,
    finished_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (chat_id) REFERENCES groups(chat_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS players (
    player_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    role TEXT,
    team TEXT CHECK (team IN ('peaceful', 'shadow', 'neutral') OR team IS NULL),
    is_alive INTEGER NOT NULL DEFAULT 1 CHECK (is_alive IN (0, 1)),
    self_heals_used INTEGER NOT NULL DEFAULT 0,
    saved_count INTEGER NOT NULL DEFAULT 0,
    death_reason TEXT,
    death_day INTEGER,
    UNIQUE (game_id, user_id),
    FOREIGN KEY (game_id) REFERENCES games(game_id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS game_actions (
    action_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER NOT NULL,
    day_number INTEGER NOT NULL,
    actor_id INTEGER NOT NULL,
    target_id INTEGER,
    action_type TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (game_id, day_number, actor_id, action_type),
    FOREIGN KEY (game_id) REFERENCES games(game_id) ON DELETE CASCADE,
    FOREIGN KEY (actor_id) REFERENCES users(user_id) ON DELETE CASCADE,
    FOREIGN KEY (target_id) REFERENCES users(user_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS votes (
    vote_id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER NOT NULL,
    day_number INTEGER NOT NULL,
    voter_id INTEGER NOT NULL,
    target_id INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (game_id, day_number, voter_id),
    FOREIGN KEY (game_id) REFERENCES games(game_id) ON DELETE CASCADE,
    FOREIGN KEY (voter_id) REFERENCES users(user_id) ON DELETE CASCADE,
    FOREIGN KEY (target_id) REFERENCES users(user_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS inventory (
    inventory_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    item_key TEXT NOT NULL,
    quantity INTEGER NOT NULL DEFAULT 0 CHECK (quantity >= 0),
    UNIQUE (user_id, item_key),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS transactions (
    tx_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    currency TEXT NOT NULL CHECK (currency IN ('coins', 'diamonds', 'kzt')),
    amount INTEGER NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS suggestions (
    suggestion_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    chat_id INTEGER,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS feedbacks (
    feedback_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS next_game_notifications (
    chat_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (chat_id, user_id),
    FOREIGN KEY (chat_id) REFERENCES groups(chat_id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS group_stats (
    chat_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    games_played INTEGER NOT NULL DEFAULT 0,
    games_won INTEGER NOT NULL DEFAULT 0,
    rating INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (chat_id, user_id),
    FOREIGN KEY (chat_id) REFERENCES groups(chat_id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_games_chat_status ON games(chat_id, status);
CREATE INDEX IF NOT EXISTS idx_players_game_alive ON players(game_id, is_alive);
CREATE INDEX IF NOT EXISTS idx_actions_game_day ON game_actions(game_id, day_number);
CREATE INDEX IF NOT EXISTS idx_votes_game_day ON votes(game_id, day_number);
CREATE INDEX IF NOT EXISTS idx_users_rating ON users(rating DESC);
CREATE INDEX IF NOT EXISTS idx_group_stats_chat_rating ON group_stats(chat_id, rating DESC);
"""
