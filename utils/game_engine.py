"""
ShadowKZ Bot - Core Game Engine
Рөл үлестіру, 6 кезеңді түн фазасы, күндізгі дауыс беру және мұрагерлік логикасы.
Бұл модуль Telegram мен дерекқордан тәуелсіз (таза логика), сондықтан оны оңай тестілеуге болады.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
import html
import random
from typing import Any, Iterable, Mapping, Optional

from database.models import (
    ROLE_INFO,
    TEAMS,
    build_role_pool,
    check_winner,
    get_bonus_winners,
)


@dataclass(frozen=True)
class NightAction:
    """Бір ойыншының түнгі әрекеті"""
    actor_id: int
    action_type: str  # block, protect, heal, kill, check, inspect, hint
    target_id: Optional[int] = None


@dataclass
class NightResult:
    """Түн фазасының толық есептелген нәтижесі"""
    killed_ids: list[int] = field(default_factory=list)
    death_reasons: dict[int, str] = field(default_factory=dict)
    blocked_ids: set[int] = field(default_factory=set)
    saved_by_doctor: list[int] = field(default_factory=list)
    saved_by_bodyguard: list[int] = field(default_factory=list)
    lucky_dodges: list[int] = field(default_factory=list)
    shields_consumed: list[int] = field(default_factory=list)
    fake_docs_consumed: list[int] = field(default_factory=list)
    investigations: dict[int, str] = field(default_factory=dict)
    wanderer_reports: dict[int, str] = field(default_factory=dict)
    wizard_hints: dict[int, str] = field(default_factory=dict)
    self_heal_used_by: list[int] = field(default_factory=list)
    promotions: dict[int, str] = field(default_factory=dict)  # user_id -> new role_key
    winner: Optional[str] = None
    bonus_winners: list[int] = field(default_factory=list)


@dataclass
class DayVoteResult:
    """Күндізгі дауыс берудің толық нәтижесі"""
    eliminated_id: Optional[int] = None
    death_reason: Optional[str] = None
    retaliated_id: Optional[int] = None
    vote_counts: dict[int, int] = field(default_factory=dict)
    is_tie: bool = False
    promotions: dict[int, str] = field(default_factory=dict)  # user_id -> new role_key
    winner: Optional[str] = None
    bonus_winners: list[int] = field(default_factory=list)


def assign_roles_with_preferences(
    player_ids: Iterable[int],
    preferred_teams: Optional[Mapping[int, str]] = None,
    rng: Optional[random.Random] = None,
) -> tuple[dict[int, str], dict[int, str]]:
    """
    Ойыншыларға 4–30 ережесіне сай рөл үлестіру, рөл билеттерін ескеріп.

    Қайтарады:
      - assignments: {user_id: role_key}
      - used_tickets: {user_id: team} (тек нақты орындалған билеттер ғана)
    """
    ids = list(player_ids)
    pool = build_role_pool(len(ids))
    shuffler = rng if rng is not None else random.SystemRandom()
    shuffler.shuffle(pool)

    assignments: dict[int, str] = {}
    used_tickets: dict[int, str] = {}

    if preferred_teams:
        # Команда бойынша қолжетімді рөлдерді топтау
        roles_by_team: dict[str, list[str]] = {}
        for role_key in pool:
            team = ROLE_INFO[role_key].team
            roles_by_team.setdefault(team, []).append(role_key)

        pref_order = list(ids)
        shuffler.shuffle(pref_order)
        remaining_ids: list[int] = []
        for uid in pref_order:
            wanted = preferred_teams.get(uid)
            if wanted and roles_by_team.get(wanted):
                role_key = roles_by_team[wanted].pop()
                assignments[uid] = role_key
                used_tickets[uid] = wanted
            else:
                remaining_ids.append(uid)

        remaining_pool: list[str] = []
        for team_roles in roles_by_team.values():
            remaining_pool.extend(team_roles)
        shuffler.shuffle(remaining_pool)
        for uid, role_key in zip(remaining_ids, remaining_pool):
            assignments[uid] = role_key
    else:
        for uid, role_key in zip(ids, pool):
            assignments[uid] = role_key

    return assignments, used_tickets


def assign_roles(
    player_ids: Iterable[int],
    rng: Optional[random.Random] = None,
) -> dict[int, str]:
    """Ойыншыларға 4–30 ережесіне сай рөлдерді кездейсоқ үлестіру."""
    assignments, _ = assign_roles_with_preferences(player_ids, rng=rng)
    return assignments


def _apply_succession(
    player_map: dict[int, dict[str, Any]],
    chooser: random.Random,
) -> dict[int, str]:
    """
    Бас жендет өлсе -> Жендет, Тергеуші өлсе -> Кіші тергеуші мұрагерлігі.
    Қайтарады: {user_id: жаңа_рөл_кілті}
    """
    promotions: dict[int, str] = {}

    alive_bosses = [p for p in player_map.values() if p["is_alive"] and p["role"] == "boss"]
    if not alive_bosses:
        candidates = [p for p in player_map.values() if p["is_alive"] and p["role"] == "henchman"]
        if candidates:
            promoted = chooser.choice(candidates)
            promoted["role"] = "boss"
            promoted["team"] = ROLE_INFO["boss"].team
            promotions[int(promoted["user_id"])] = "boss"

    alive_detectives = [p for p in player_map.values() if p["is_alive"] and p["role"] == "detective"]
    if not alive_detectives:
        candidates = [p for p in player_map.values() if p["is_alive"] and p["role"] == "junior_detective"]
        if candidates:
            promoted = chooser.choice(candidates)
            promoted["role"] = "detective"
            promoted["team"] = ROLE_INFO["detective"].team
            promotions[int(promoted["user_id"])] = "detective"

    return promotions


def _expected_action_types(role_key: str) -> set[str]:
    """Әр рөлге рұқсат етілген түнгі әрекет түрлері"""
    return {
        "butterfly": {"block"},
        "wizard": {"block", "hint"},
        "bodyguard": {"protect"},
        "doctor": {"heal"},
        "boss": {"kill"},
        "killer": {"kill"},
        "sniper": {"kill"},
        "detective": {"check"},
        "journalist": {"inspect"},
    }.get(role_key, set())


def resolve_night(
    players: Iterable[Mapping[str, Any]],
    actions: Iterable[NightAction],
    *,
    rng: Optional[random.Random] = None,
    fake_doc_users: Optional[set[int]] = None,
    shield_users: Optional[set[int]] = None,
    include_bonus_winners: bool = True,
) -> NightResult:
    """
    Түн фазасын 6 кезеңді қатаң реттілікпен есептеу:
      1. Блоктау (Түнгі көбелек, Сиқыршы)
      2. Қорғау / Емдеу (Оққағар, Емші)
      3. Шабуылдар (Бас жендет, Қаныпезер, Мерген) + Қалқан (shield) + Сәттібек (50%)
      4. Тексеру / Ақпарат (Тергеуші, Тілші, Сиқыршы жорамалы, Кезбе)
      5. Кек алу (Кекшіл) және Мерген қателігі
      6. Мұрагерлік (Бас жендет -> Жендет, Тергеуші -> Кіші тергеуші) және жеңіс тексеруі
    """
    chooser = rng if rng is not None else random.SystemRandom()
    fake_docs = fake_doc_users or set()
    shields = shield_users or set()

    # Терең көшірме — бастапқы тізімді өзгертпеу үшін
    player_map: dict[int, dict[str, Any]] = {}
    for p in players:
        uid = int(p["user_id"])
        player_map[uid] = {
            "user_id": uid,
            "role": p.get("role"),
            "team": p.get("team"),
            "is_alive": bool(p.get("is_alive", True)),
            "self_heals_used": int(p.get("self_heals_used", 0)),
            "saved_count": int(p.get("saved_count", 0)),
            "full_name": p.get("full_name", str(uid)),
        }

    # Әр тірі ойыншының соңғы жарамды түнгі әрекетін алу
    action_by_actor: dict[int, NightAction] = {}
    for act in actions:
        actor = player_map.get(act.actor_id)
        if actor is None or not actor["is_alive"] or act.target_id is None:
            continue
        allowed = _expected_action_types(actor["role"] or "")
        if act.action_type not in allowed:
            continue
        target = player_map.get(act.target_id)
        if target is None or not target["is_alive"]:
            continue
        # Оққағар өзін қорғай алмайды
        if actor["role"] == "bodyguard" and act.target_id == act.actor_id:
            continue
        # Емші өзін тек 1 рет емдей алады
        if actor["role"] == "doctor" and act.target_id == act.actor_id and actor["self_heals_used"] >= 1:
            continue
        # Шабуылдаушылар өзіне шабуыл жасай алмайды
        if act.action_type == "kill" and act.target_id == act.actor_id:
            continue
        action_by_actor[act.actor_id] = act

    result = NightResult()

    # 1-КЕЗЕҢ: БЛОКТАУ (өзара блок болса, екеуі де блокталады)
    for actor_id, act in action_by_actor.items():
        if act.action_type == "block" and act.target_id is not None:
            result.blocked_ids.add(act.target_id)

    active_actions: dict[int, NightAction] = {
        actor_id: act
        for actor_id, act in action_by_actor.items()
        if actor_id not in result.blocked_ids
    }

    # 2-КЕЗЕҢ: ҚОРҒАУ ЖӘНЕ ЕМДЕУ
    doctors_on_target: dict[int, list[int]] = {}
    bodyguards_on_target: dict[int, list[int]] = {}

    for actor_id, act in active_actions.items():
        target_id = act.target_id
        if target_id is None:
            continue
        if act.action_type == "heal":
            doctors_on_target.setdefault(target_id, []).append(actor_id)
            if target_id == actor_id:
                result.self_heal_used_by.append(actor_id)
                player_map[actor_id]["self_heals_used"] += 1
        elif act.action_type == "protect":
            bodyguards_on_target.setdefault(target_id, []).append(actor_id)

    # 3-КЕЗЕҢ: ШАБУЫЛДАР
    attackers_by_target: dict[int, list[tuple[int, str]]] = {}
    for actor_id, act in active_actions.items():
        if act.action_type != "kill" or act.target_id is None:
            continue
        actor_role = player_map[actor_id]["role"]
        reason_map = {
            "boss": "shadow_attack",
            "killer": "killer_attack",
            "sniper": "sniper_shot",
        }
        attackers_by_target.setdefault(act.target_id, []).append(
            (actor_id, reason_map.get(actor_role, "night_attack"))
        )

    killed_set: set[int] = set()
    sniper_killed_peaceful: list[int] = []
    bodyguard_saved_set: set[int] = set()
    doctor_saved_set: set[int] = set()
    saved_target_ids: set[int] = set()

    for target_id, attackers in attackers_by_target.items():
        target = player_map[target_id]
        bg_list = bodyguards_on_target.get(target_id, [])
        doc_list = doctors_on_target.get(target_id, [])

        if bg_list or doc_list:
            saved_target_ids.add(target_id)
            for bg_id in bg_list:
                bodyguard_saved_set.add(bg_id)
                player_map[bg_id]["saved_count"] += 1
            for doc_id in doc_list:
                doctor_saved_set.add(doc_id)
            continue

        # Дүкен қалқаны (shield) — бір реттік қорғаныс
        if target_id in shields:
            saved_target_ids.add(target_id)
            result.shields_consumed.append(target_id)
            continue

        # Сәттібек пассивті қорғанысы (50%)
        if target["role"] == "lucky" and chooser.random() < 0.5:
            result.lucky_dodges.append(target_id)
            continue

        killed_set.add(target_id)
        # Бірінші шабуыл себебін тіркеу
        result.death_reasons[target_id] = attackers[0][1]
        for att_id, att_reason in attackers:
            if att_reason == "sniper_shot" and target["team"] == "peaceful":
                sniper_killed_peaceful.append(att_id)

    result.saved_by_bodyguard = sorted(bodyguard_saved_set)
    result.saved_by_doctor = sorted(doctor_saved_set)
    result.shields_consumed.sort()

    # 4-КЕЗЕҢ: ТЕКСЕРУ ЖӘНЕ АҚПАРАТ (өлген тексеруші хабар жібере алмайды)
    acted_roles: list[str] = [
        ROLE_INFO[player_map[aid]["role"]].label
        for aid in active_actions
        if player_map[aid]["role"] in ROLE_INFO
    ]

    fake_docs_used_set: set[int] = set()
    for actor_id, act in active_actions.items():
        if actor_id in killed_set or act.target_id is None:
            continue
        target = player_map[act.target_id]
        safe_target_name = html.escape(str(target["full_name"]))
        if act.action_type == "check":
            if act.target_id in fake_docs and target["team"] != "peaceful":
                shown_team = "peaceful"
                fake_docs_used_set.add(act.target_id)
            else:
                shown_team = target["team"]
            team_label = TEAMS.get(shown_team or "", "Белгісіз")
            result.investigations[actor_id] = (
                f"🕵 Тексеру нәтижесі: <b>{safe_target_name}</b> — <b>{team_label}</b>."
            )
        elif act.action_type == "inspect":
            role_def = ROLE_INFO.get(target["role"] or "")
            role_label = role_def.label if role_def else "Белгісіз"
            result.investigations[actor_id] = (
                f"📰 Тілші дерегі: <b>{safe_target_name}</b> — <b>{role_label}</b>."
            )
        elif act.action_type == "hint":
            if acted_roles:
                hint_role = chooser.choice(acted_roles)
                result.wizard_hints[actor_id] = (
                    f"✨ Сиқырлы жорамал: осы түні <b>{hint_role}</b> әрекет жасады."
                )
            else:
                result.wizard_hints[actor_id] = (
                    "✨ Сиқырлы жорамал: бұл түн ерекше тыныш өтті."
                )

    result.fake_docs_consumed = sorted(fake_docs_used_set)

    # Кезбе пассивті есебі (нақты түнгі оқиғаларға негізделген)
    wanderer_clues: list[str] = []
    for tid in sorted(saved_target_ids):
        tname = html.escape(str(player_map[tid]["full_name"]))
        wanderer_clues.append(
            f"🚶 Кезбе бақылауы: түнде <b>{tname}</b> үйінің маңында арпалыс болды, бірақ ол аман қалды!"
        )
    for tid in result.lucky_dodges:
        tname = html.escape(str(player_map[tid]["full_name"]))
        wanderer_clues.append(
            f"🚶 Кезбе бақылауы: түнде <b>{tname}</b> ғажайыппен қауіптен құтылып кетті!"
        )
    for tid in sorted(result.blocked_ids):
        tname = html.escape(str(player_map[tid]["full_name"]))
        wanderer_clues.append(
            f"🚶 Кезбе бақылауы: түнде біреу <b>{tname}</b> ойыншысының жолын кесті."
        )
    for aid, act in active_actions.items():
        if act.target_id is None:
            continue
        role_key = player_map[aid]["role"]
        if role_key in ROLE_INFO:
            tname = html.escape(str(player_map[act.target_id]["full_name"]))
            wanderer_clues.append(
                f"🚶 Кезбе бақылауы: түнде <b>{tname}</b> үйіне <b>{ROLE_INFO[role_key].label}</b> барғанын байқадың."
            )

    for uid, p in player_map.items():
        if p["is_alive"] and p["role"] == "wanderer" and uid not in result.blocked_ids and uid not in killed_set:
            if wanderer_clues:
                result.wanderer_reports[uid] = chooser.choice(wanderer_clues)
            else:
                result.wanderer_reports[uid] = (
                    "🚶 Кезбе бақылауы: түнде көше тып-тыныш болды."
                )

    # 5-КЕЗЕҢ: КЕК АЛУ ЖӘНЕ МЕРГЕН ҚАТЕЛІГІ (қорғаныс бұларды тоқтатпайды)
    retaliation_kills: dict[int, str] = {}
    for target_id in list(killed_set):
        if player_map[target_id]["role"] == "vengeful":
            attackers = [att_id for att_id, _ in attackers_by_target.get(target_id, []) if att_id not in killed_set]
            if attackers:
                victim_id = chooser.choice(attackers)
                retaliation_kills[victim_id] = "vengeful"

    for sniper_id in sniper_killed_peaceful:
        if sniper_id not in killed_set and sniper_id not in retaliation_kills:
            retaliation_kills[sniper_id] = "sniper_guilt"

    for uid, reason in retaliation_kills.items():
        killed_set.add(uid)
        result.death_reasons[uid] = reason

    # Барлық өлімдерді қолдану
    for uid in killed_set:
        player_map[uid]["is_alive"] = False
    result.killed_ids = sorted(killed_set)

    # 6-КЕЗЕҢ: МҰРАГЕРЛІК ЖӘНЕ ЖЕҢІС ТЕКСЕРУІ
    result.promotions = _apply_succession(player_map, chooser)

    alive_list = [p for p in player_map.values() if p["is_alive"]]
    result.winner = check_winner(alive_list)
    if result.winner is not None and include_bonus_winners:
        result.bonus_winners = get_bonus_winners(player_map.values())

    return result


def resolve_day_votes(
    players: Iterable[Mapping[str, Any]],
    votes: Mapping[int, Optional[int]],
    *,
    rng: Optional[random.Random] = None,
    include_bonus_winners: bool = True,
) -> DayVoteResult:
    """
    Күндізгі дауыс беруді есептеу.

    - Тірі емес ойыншылардың дауыстары мен None (өткізіп жіберу) ескерілмейді.
    - Тең дауыс болса ешкім ойыннан шықпайды.
    - Кекшіл шығарылса, оған дауыс бергендердің бірін бірге ала кетеді.
    - Мұрагерлік және жеңіс шарттары автоматты тексеріледі.
    """
    chooser = rng if rng is not None else random.SystemRandom()

    player_map: dict[int, dict[str, Any]] = {}
    for p in players:
        uid = int(p["user_id"])
        player_map[uid] = {
            "user_id": uid,
            "role": p.get("role"),
            "team": p.get("team"),
            "is_alive": bool(p.get("is_alive", True)),
            "saved_count": int(p.get("saved_count", 0)),
        }

    counts: Counter[int] = Counter()
    voters_by_target: dict[int, list[int]] = {}
    for voter_id, target_id in votes.items():
        voter = player_map.get(int(voter_id))
        if voter is None or not voter["is_alive"] or target_id is None:
            continue
        tid = int(target_id)
        target = player_map.get(tid)
        if target is None or not target["is_alive"]:
            continue
        counts[tid] += 1
        voters_by_target.setdefault(tid, []).append(int(voter_id))

    result = DayVoteResult(vote_counts=dict(counts))
    if not counts:
        result.is_tie = True
        return result

    max_votes = max(counts.values())
    top_targets = [tid for tid, cnt in counts.items() if cnt == max_votes]
    if len(top_targets) != 1:
        result.is_tie = True
        return result

    eliminated_id = top_targets[0]
    result.eliminated_id = eliminated_id
    result.death_reason = "voted"
    player_map[eliminated_id]["is_alive"] = False

    # Кекшіл күндіз шығарылса — оған дауыс бергендердің бірін ала кетеді
    if player_map[eliminated_id]["role"] == "vengeful":
        candidates = [vid for vid in voters_by_target.get(eliminated_id, []) if player_map[vid]["is_alive"]]
        if candidates:
            victim_id = chooser.choice(candidates)
            player_map[victim_id]["is_alive"] = False
            result.retaliated_id = victim_id

    result.promotions = _apply_succession(player_map, chooser)

    alive_list = [p for p in player_map.values() if p["is_alive"]]
    result.winner = check_winner(alive_list)
    if result.winner is not None and include_bonus_winners:
        result.bonus_winners = get_bonus_winners(player_map.values())

    return result
