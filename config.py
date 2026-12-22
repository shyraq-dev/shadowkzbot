"""
ShadowKZ Bot - Configuration
Боттың барлық конфигурациясы
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
import os
from dotenv import load_dotenv


def calculate_team_counts(player_count: int) -> dict[str, int]:
    """
    Ойыншылар санына қарай командалар санын есептеу.

    - Көлеңкелі топ: n // 3 (тура әр 3 ойыншыға +1)
    - Бейтарап: 17-ден бастап әр 3 ойыншыға +1 (17, 20, 23, 26 -> 1..4)
    - Бейбіт тұрғындар: қалғаны
    """
    if player_count < 4 or player_count > 30:
        raise ValueError(f"Ойыншылар саны 4–30 аралығында болуы керек (алынды: {player_count})!")

    shadow = player_count // 3
    if player_count < 17:
        neutral = 0
    elif player_count < 20:
        neutral = 1
    elif player_count < 23:
        neutral = 2
    elif player_count < 26:
        neutral = 3
    else:
        neutral = 4

    peaceful = player_count - shadow - neutral
    return {"peaceful": peaceful, "shadow": shadow, "neutral": neutral}


def _default_role_distribution() -> dict[int, dict[str, int]]:
    """4–30 ойыншыға арналған әдепкі команда бөлінісі"""
    return {n: calculate_team_counts(n) for n in range(4, 31)}


def _default_exchange_rates() -> dict[str, dict[int, int]]:
    """Валюталарды айырбастау бағамы (1💎 = 100🪙, арбитражсыз)"""
    return {
        "diamond_to_coin": {
            1: 100,
            2: 200,
            5: 500,
        },
        "coin_to_diamond": {
            100: 1,
            200: 2,
            500: 5,
        },
    }


def _default_shop_prices() -> dict:
    """Дүкендегі бағалар (₸, 🪙, 💎)"""
    return {
        # Алмаз сатып алу (₸)
        "diamonds": {
            1: 250,
            2: 500,
            5: 750,
        },
        # Тиын сатып алу (₸)
        "coins": {
            200: 500,
            500: 750,
            1000: 1000,
        },
        # Заттар (🪙 немесе 💎)
        "items": {
            "fake_document": {"coins": 200, "diamonds": 0},
            "shield": {"coins": 500, "diamonds": 0},
            "role_peaceful": {"coins": 0, "diamonds": 5},
            "role_neutral": {"coins": 0, "diamonds": 10},
            "role_shadow": {"coins": 0, "diamonds": 20},
        },
    }


def _parse_int_env(name: str, default: int = 0) -> int:
    """Орта айнымалысын бүтін санға қауіпсіз түрлендіру"""
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw.strip())
    except ValueError as exc:
        raise ValueError(f"{name} бүтін сан болуы керек (алынды: {raw!r})!") from exc


def _parse_bool_env(name: str, default: bool = False) -> bool:
    """Орта айнымалысын bool мәніне қауіпсіз түрлендіру"""
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class DatabaseConfig:
    """Database конфигурациясы"""
    path: str


@dataclass
class TgBot:
    """Telegram Bot конфигурациясы"""
    token: str
    owner_id: int
    payment_token: Optional[str] = None


@dataclass
class GameConfig:
    """Ойын конфигурациясы"""
    min_players: int = 4
    max_players: int = 30
    registration_time: int = 60  # секунд
    extend_time: int = 30  # /extend командасы үшін қосымша секунд

    # Рөлдердің бөлінуі (ойыншылар санына қарай)
    role_distribution: dict[int, dict[str, int]] = field(
        default_factory=_default_role_distribution
    )


@dataclass
class EconomyConfig:
    """Экономика конфигурациясы"""
    # Сыйлықтар (жеңіліс мәндері теріс таңбамен сақталады — балансқа тікелей қосылады)
    win_coins: int = 100
    lose_coins: int = -50
    win_rating: int = 10
    lose_rating: int = -5
    streak_diamonds: int = 5  # 5 ойын қатарынан жеңгенге
    streak_required: int = 5  # қанша ойын қатарынан жеңу керек

    # Айырбастау (💎 ↔ 🪙)
    exchange_rates: dict[str, dict[int, int]] = field(
        default_factory=_default_exchange_rates
    )

    # Сатып алу бағалары (₸)
    shop_prices: dict = field(default_factory=_default_shop_prices)


@dataclass
class Config:
    """Жалпы конфигурация"""
    tg_bot: TgBot
    db: DatabaseConfig
    game: GameConfig
    economy: EconomyConfig
    debug: bool = False


def load_config(path: Optional[str] = None) -> Config:
    """
    Конфигурацияны жүктеу

    Args:
        path: .env файлының жолы (опционалды)

    Returns:
        Config: Толық конфигурация объектісі
    """
    if path:
        load_dotenv(dotenv_path=path, override=True)
    else:
        default_env = Path(__file__).resolve().parent / ".env"
        load_dotenv(
            dotenv_path=default_env if default_env.exists() else None,
            override=False,
        )

    payment_token = os.getenv("PAYMENT_TOKEN", "").strip() or None

    return Config(
        tg_bot=TgBot(
            token=os.getenv("BOT_TOKEN", "").strip(),
            owner_id=_parse_int_env("OWNER_ID", 0),
            payment_token=payment_token,
        ),
        db=DatabaseConfig(
            path=os.getenv("DATABASE_PATH", "shadowkz.db").strip()
        ),
        game=GameConfig(),
        economy=EconomyConfig(),
        debug=_parse_bool_env("DEBUG", False),
    )


def validate_config(config: Config) -> bool:
    """
    Конфигурацияның дұрыстығын тексеру

    Args:
        config: Config объектісі

    Returns:
        bool: Дұрыс болса True
    """
    if not config.tg_bot.token:
        raise ValueError("BOT_TOKEN орнатылмаған!")

    if ":" not in config.tg_bot.token or any(ch.isspace() for ch in config.tg_bot.token):
        raise ValueError("BOT_TOKEN форматы қате!")

    if config.tg_bot.owner_id <= 0:
        raise ValueError("OWNER_ID оң бүтін сан болуы керек!")

    if not config.db.path:
        raise ValueError("DATABASE_PATH бос болмауы керек!")

    if config.game.min_players < 4:
        raise ValueError("Минималды ойыншылар саны 4-тен кем болмауы керек!")

    if config.game.max_players > 30:
        raise ValueError("Максималды ойыншылар саны 30-дан көп болмауы керек!")

    if config.game.min_players > config.game.max_players:
        raise ValueError("min_players мәні max_players мәнінен үлкен болмауы керек!")

    if config.game.registration_time <= 0 or config.game.extend_time <= 0:
        raise ValueError("Тіркеу және ұзарту уақыты 0-ден үлкен болуы керек!")

    for player_count, distribution in config.game.role_distribution.items():
        if any(count < 0 for count in distribution.values()):
            raise ValueError(f"{player_count} ойыншы рөлдерінде теріс мән бар!")
        if sum(distribution.values()) != player_count:
            raise ValueError(
                f"{player_count} ойыншы үшін рөлдер қосындысы сәйкес келмейді!"
            )

    d2c = config.economy.exchange_rates.get("diamond_to_coin", {})
    c2d = config.economy.exchange_rates.get("coin_to_diamond", {})
    for diamonds_in, coins_out in d2c.items():
        if diamonds_in <= 0 or coins_out <= 0:
            raise ValueError("Айырбастау бағамы оң сандар болуы керек!")
    for coins_in, diamonds_out in c2d.items():
        if coins_in <= 0 or diamonds_out <= 0:
            raise ValueError("Айырбастау бағамы оң сандар болуы керек!")

    for diamonds_in, coins_out in d2c.items():
        for coins_in, diamonds_out in c2d.items():
            # (coins_out / diamonds_in) * (diamonds_out / coins_in) > 1 болса арбитраж бар
            if coins_out * diamonds_out > diamonds_in * coins_in:
                raise ValueError(
                    "Айырбастау бағамдарында циклдық арбитраж анықталды: "
                    f"{diamonds_in}💎 → {coins_out}🪙 және {coins_in}🪙 → {diamonds_out}💎!"
                )

    return True


if __name__ == "__main__":
    try:
        config = load_config()
        validate_config(config)
        print("✅ Конфигурация дұрыс!")
        print("🤖 Bot Token: орнатылған")
        print(f"👤 Owner ID: {config.tg_bot.owner_id}")
        print(f"💾 Database: {config.db.path}")
        print(f"🎮 Min/Max players: {config.game.min_players}/{config.game.max_players}")
        print(f"💰 Win reward: {config.economy.win_coins}🪙, {config.economy.win_rating}⭐")
        print(f"🐞 Debug: {config.debug}")
    except ValueError as e:
        print(f"❌ Қате: {e}")
