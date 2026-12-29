# 🎭 ShadowKZ - Қазақша Mafia Telegram Боты

Қазақ тіліндегі Mafia ойыны ботының жобасы. 16 рөл, ойын логикасы, экономика жүйесі және статистика жоспарланған.

> **Ағымдағы күйі:** ✅ `v1.1` дайын (`v1.0` толық функционал + `/settings`, үнсіз режим, Кезбе бақылауы, бейтарап бонус баптауы, GitHub Actions CI және unit-тесттер).

[![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)](https://python.org)
[![aiogram](https://img.shields.io/badge/aiogram-3.24-blue.svg)](https://docs.aiogram.dev)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

---

## 📋 Мазмұны

- [Ерекшеліктері](#-ерекшеліктері)
- [Орнату](#-орнату)
- [Конфигурация](#️-конфигурация)
- [Команда тізімі](#-команда-тізімі)
- [Рөлдер](#-рөлдер)
- [Ойын ағыны](#-ойын-ағыны)
- [Экономика](#-экономика)
- [Database](#-database-құрылымы)
- [Әзірлеу](#-әзірлеу)

---

## ✨ Ерекшеліктері

### 🎮 Ойын
- ✅ **16 рөл**: 9 бейбіт, 3 көлеңкелі, 4 бейтарап (`4–30` ойыншы, `shadow = n // 3`)
- ✅ **Толық ойын циклі**: Тіркеу → Түн → Таң → Талқылау → Дауыс беру → Жеңіс (`utils/game_engine.py`, `handlers/`)
- ✅ **Автоматты таймерлер**: Конфигурациядан және топ баптауларынан басқарылады
- ✅ **Жеңіс шарттары**: Бейбіт, Көлеңкелі, Қаныпезер, Тең ойын + қосалқы бейтарап жеңістер
- ✅ **Пассивті рөлдер**: Сәттібек (50%), Кекшіл (кек), Кіші тергеуші, Кезбе

### 💰 Экономика
- ✅ **Екі валюта**: Тиын (🪙) және Алмаз (💎) — атомарлы баланс және транзакциялар
- ✅ **Дүкен**: `/shop` — `shield`, `fake_document`, рөл билеттері және `💎 ↔ 🪙` айырбастау
- ✅ **Сыйлықтар**: Жеңіс/жеңіліс, win streak (`record_game_result`)
- ✅ **Рейтинг жүйесі**: Жеке (`/top`) және топ рейтингі (`/stats`)

### 📊 Статистика
- ✅ **Жеке профиль**: `/profile` — баланс, ойындар, жеңіс пайызы, серия, инвентарь
- ✅ **Топ статистикасы**: `/stats` (Топ-50)
- ✅ **Жалпы рейтинг**: `/top` (Топ-15)

---

## 🚀 Орнату

### Талаптар
- Python 3.10+
- pip
- Virtual environment (ұсынылады)

### Қадамдар

```bash
# 1. Репозиторийді клондау
git clone https://github.com/shyraq-dev/shadowkzbot.git
cd shadowkzbot

# 2. Virtual environment құру
python -m venv venv
source venv/bin/activate  # Linux/Mac
# venv\Scripts\activate  # Windows

# 3. Тәуелділіктерді орнату
pip install -r requirements.txt

# 4. Конфигурация
cp .env.example .env
nano .env  # BOT_TOKEN және OWNER_ID енгізу

# 5. Конфигурацияны тексеру
python config.py

# 6. Негізгі тесттерді іске қосу
python -m unittest discover -s tests -v

# 7. Ботты іске қосу
python main.py
```

---

## ⚙️ Конфигурация

### .env файл

```env
BOT_TOKEN=1234567890:ABCdefGHIjklMNOpqrsTUVwxyz  # @BotFather-тен
OWNER_ID=123456789                                # Сіздің Telegram ID
DATABASE_PATH=shadowkz.db                         # Database файлы
PAYMENT_TOKEN=                                    # Опция (төлем үшін)
DEBUG=false                                       # Әзірлеу режимі
```

### config.py параметрлері

```python
# Ойын
min_players: 4              # Минимум
max_players: 30             # Максимум
registration_time: 60       # Тіркеу (сек)
extend_time: 30             # /extend қосымша уақыты (сек)

# Экономика
win_coins: 100              # Жеңіс (🪙)
lose_coins: -50             # Жеңіліс (🪙, теріс таңбамен сақталады)
win_rating: 10              # Жеңіс рейтингі (⭐)
lose_rating: -5             # Жеңіліс рейтингі (⭐)
streak_diamonds: 5          # Win streak сыйлығы (💎)
streak_required: 5          # Win streak үшін қажетті қатар жеңіс саны

# Дүкен
items: {'fake_document': 200, 'shield': 500}  # 🪙
roles: {'peaceful': 5, 'neutral': 10, 'shadow': 20}  # 💎
```

---

## 📝 Команда тізімі

### Жеке чатта

```
/start      - Ботты бастау
/help       - Көмек
/profile    - Профиль
/shop       - Дүкен
/roles      - Рөлдер ақпараты
/feedback   - Кері байланыс
/suggest    - Ұсыныс беру
```

### Топта

```
/game       - Ойын бастау
/cancel     - Тіркеуден шығу
/extend     - Уақытты созу
/start      - Ойынды бастау
/leave      - Ойыннан шығу
/next       - Келесі ойын хабарламасы
/stop       - Ойынды тоқтату

/rules      - Ережелер
/stats      - Топ статистикасы
/top        - Топ 15
/suggest    - Ұсыныс (топ иесіне)
```

---

## 🎭 Рөлдер

### 👥 Бейбіт тұрғындар

| Рөл | Қабілет | Түр |
|-----|---------|-----|
| 🕵 Тергеуші | Команда тексеру | Белсенді |
| 🕵 Кіші тергеуші | Тергеушіге айналу | Пассивті |
| 🧑‍⚕️ Емші | Емдеу | Белсенді |
| 🏹 Мерген | Өлтіру | Белсенді |
| 🦋 Түнгі көбелек | Блоктау | Белсенді |
| 👳 Кезбе | Ақпарат алу | Пассивті |
| 👲 Сәттібек | 50% қорғаныс | Пассивті |
| 😠 Кекшіл | Кек алу | Пассивті |
| 👱 Бейбіт тұрғын | - | - |

### 🌑 Көлеңкелі топ

| Рөл | Қабілет | Түр |
|-----|---------|-----|
| 🤵🏻 Бас жендет | Өлтіру (команда) | Белсенді |
| 🥷 Жендет | Boss-ты қолдау | Пассивті |
| 🧑‍🏫 Тілші | Рөл тексеру | Белсенді |

### ⚖️ Бейтарап

| Рөл | Қабілет | Жеңіс шарты |
|-----|---------|-------------|
| 🧑‍✈️ Оққағар | Қорғау | Біреуді қорғау |
| 🤭 Сөзуар | Өсек | Тірі қалу |
| 😜 Қаныпезер | Өлтіру | Соңғы болу |
| 🧙‍♂️ Сиқыршы | Білу/блоктау | Тірі қалу |

---

## 🎲 Ойын ағыны

```
1. ТІРКЕУ (60с)
   /game → [[Қосылу]] → 4-30 ойыншы
   
2. РӨЛДЕР ҮЛЕСТІРІЛЕДІ
   Әр ойыншыға жеке хабарлама
   
3. ТҮН (60с)
   Рөлдер әрекет жасайды
   
4. ТАҢ
   Өлгендер + рөлдер
   
5. ТАЛҚЫЛАУ (60с)
   Күдіктілерді айту
   
6. ДАУЫС БЕРУ (45с)
   [[Ойыншы 1]] [[Ойыншы 2]]...
   
7. НӘТИЖЕ
   Өлтірілген + рөл
   
8. ЖЕҢІС немесе 3-ке қайту
```

---

## 💰 Экономика

### Валюталар

**🪙 Тиын** - Ойын сыйлықтары, дүкен  
**💎 Алмаз** - Win streak, рөлдер

### Дүкен

| Санат | Зат | Баға |
|-------|-----|------|
| Заттар | 📄 Құжат (`fake_document`) | 200🪙 |
| | 🛡 Қорғаныс (`shield`) | 500🪙 |
| Рөлдер | 🎭 Бейбіт | 5💎 |
| | 🎭 Бейтарап | 10💎 |
| | 🎭 Көлеңкелі | 20💎 |
| Айырбастау | 1💎 | 100🪙 |
| | 2💎 | 200🪙 |
| | 5💎 | 500🪙 |

### Сыйлықтар

```
Жеңіс:     +100🪙, +10⭐
Жеңіліс:   -50🪙, -5⭐
Win streak (5×): +5💎
```

---

## 🗄 Database құрылымы

```
users               - Қолданушылар (баланс, статистика)
groups              - Топтар (настройкалар)
games               - Ойындар (статус, күн)
players             - Ойыншылар (рөл, команда)
game_actions        - Әрекеттер
votes               - Дауыстар
inventory           - Заттар
transactions        - Транзакциялар
suggestions         - Ұсыныстар
feedbacks           - Кері байланыс
next_game_notifications - Хабарламалар
group_stats         - Топ статистикасы
```

---

## 👨‍💻 Әзірлеу

### Құрылым

```
shadowkzbot/
├── main.py                    # Бастау
├── config.py                  # Конфиг (4–30, n // 3)
├── requirements.txt           # Тәуелділіктер
├── .env.example               # Орта айнымалылары үлгісі
├── README.md                  # Құжаттама
│
├── database/                  # Database
│   ├── __init__.py            # Экспорттар (lazy Database)
│   ├── models.py              # 16 рөл, ережелер, SQL схема
│   └── db.py                  # Асинхронды CRUD (aiosqlite)
│
├── utils/                     # Ойын логикасы
│   ├── __init__.py            # Экспорттар
│   └── game_engine.py         # 6 кезеңді түн, дауыс беру, мұрагерлік
│
├── keyboards/                 # Батырмалар
│   ├── __init__.py            # Экспорттар
│   ├── game.py                # Тіркеу, түн, Сиқыршы, дауыс беру
│   ├── private.py             # Дүкен, айырбастау, инвентарь
│   └── settings.py            # Топ баптаулары (/settings)
│
├── filters/                   # Фильтрлер
│   ├── __init__.py            # Экспорттар
│   └── admin.py               # Топ әкімшісі / бот иесін тексеру
│
├── handlers/                  # Хэндлерлер
│   ├── __init__.py            # Экспорттар
│   ├── group/
│   │   └── commands.py        # /game, /extend, /begin, /cancel, /stop, /next, /settings, үнсіз режим, /rules, /stats, /top, /suggest
│   ├── game/
│   │   ├── coordinator.py     # Таймерлер, билеттер, заттар және фазалар
│   │   └── callbacks.py       # join, leave, wizard_mode, night, vote
│   └── private/
│       └── commands.py        # /profile, /shop, /feedback, /suggest
│
├── tests/                     # Unit-тесттер
│   ├── test_core.py           # Конфиг, баланс, жеңіс шарттары, схема
│   ├── test_game_engine.py    # Түн/күн фазасының 18 сценарийі
│   ├── test_economy_and_items.py # Дүкен, айырбастау, қалқан, құжат, билеттер
│   └── test_v1_1.py           # Миграция, /settings, Wanderer, бейтарап бонус
│
└── .github/workflows/ci.yml   # GitHub Actions CI (Python 3.10 & 3.12)
```

### Жаңа рөл қосу

```python
# 1. database/models.py
ROLE_INFO['new_role'] = RoleDefinition(
    key='new_role',
    team='peaceful',
    name_kk='Жаңа',
    emoji='🆕',
    description_kk='...',
)

# 2. utils/game_engine.py
# _expected_action_types(...) және resolve_night(...) ішіне әрекет логикасын қосу

# 3. handlers/game/coordinator.py + callbacks.py
# _ACTION_PROMPTS және _ALLOWED_NIGHT_ACTIONS сөздіктеріне тіркеу
```

---

## 🐛 Қателерді шешу

```bash
# Database қатесі (алдымен резервтік көшірме жасаңыз!)
cp shadowkz.db shadowkz.db.bak
# Қайта құру тек тестілеу кезінде қауіпсіз — барлық деректер жойылады:
rm shadowkz.db && python main.py

# Import қатесі
pip install -r requirements.txt

# Конфигурация мен .env тексеру
python config.py
```

---

## 📈 Roadmap

### v1.0 ✅
- [x] `config.py` (`4–30` ойыншы, `n // 3` формуласы, валидация, арбитражсыз экономика)
- [x] `database/` (`models.py`: 16 рөл, `build_role_pool`, `check_winner`, 12 кесте; `db.py`: асинхронды CRUD + атомарлы дүкен/айырбастау)
- [x] `utils/game_engine.py` (6 кезеңді түн фазасы, дауыс беру, кек алу, мұрагерлік, `shield`, `fake_document`, рөл билеттері)
- [x] `keyboards/` және `handlers/` (ойын, топ, жеке чат командалары, дүкен, профиль)
- [x] `main.py` (`aiogram 3.x`, барлық роутерлер мен graceful shutdown)
- [x] `tests/` (32 unit-тест)

### v1.1 ✅ (Қазір)
- [x] `/settings` (таймерлер, үнсіз режим, бейтарап бонус)
- [x] Үнсіз режим (түн кезінде және өлілер хабарламасын өшіру)
- [x] Wanderer (`Кезбе`) толық оқиға логикасы
- [x] Бейтарап жеңістерді баптау (`neutral_bonus_win` + схема миграциясы)
- [x] `filters/` модулі және GitHub Actions CI (`ci.yml`)

### v2.0 (Болашақ)
- [ ] Төлем (YooKassa/Kaspi)
- [ ] Web admin
- [ ] Турнирлер
- [ ] Лигалар

---

## 📄 Лицензия

MIT License - [LICENSE](LICENSE)

---

## 👤 Байланыс

- **Telegram**: @Shyraq_Dev
- **Email**: shyraqdev@gmail.com
- **GitHub**: [shadowkzbot](https://github.com/shyraq-dev/shadowkzbot)

---

## 🙏 Алғыс

- [aiogram](https://github.com/aiogram/aiogram) командасына
- Барлық тестерге
- Қазақ тілі қауымына

---

<p align="center">
  <b>Made with ❤️ in Kazakhstan 🇰🇿</b>
</p>
