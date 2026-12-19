<p align="center">
  <img src="docs/assets/banner.svg" alt="x39ctl" width="900">
</p>

# x39ctl (по-русски)

**Неофициальная кроссплатформенная утилита для мыши Redragon / E-YOOSO X-39 PRO.**
Python-библиотека, CLI и опциональное приложение на PySide6, которые общаются с мышью
напрямую по HID — без фирменной программы, без закрытых бинарников и без привязки к Windows.

> Проект не связан с Redragon и E-YOOSO. Протокол исследован для совместимости.
> Используйте на свой риск.

## Что уже работает

- 5 DPI-ступеней, независимые X/Y, активная ступень, 50–32000 DPI;
- подсветка каждого профиля: breathing, rainbow, static, flash, off;
- экспериментальные эффекты прошивки: `mode3`–`mode8`, `static_dim`;
- цвета `#RRGGBB`, `#RGB`, `r,g,b`, имена;
- полные JSON-пресеты (DPI + подсветка для всех 5 профилей);
- аппаратные макросы: 20 слотов с сырыми 3-байтовыми событиями, импорт `.MSMACRO`;
- привязка любой из 20 физических кнопок (6 основных, 12 боковых, 2 дополнительных) к слоту макроса, повторы, возврат заводской функции;
- автоматические бэкапы, проверка записи чтением, `--dry-run`;
- CLI `x39ctl` и Python API;
- графическое приложение на PySide6: обзор, редактор DPI, подсветка, макросы и кнопки,
  пресеты и бэкапы.

Запланировано: poll rate и остальные системные настройки, системный трей, автопрофили.

## Установка

```bash
pipx install "x39ctl[hardware] @ git+https://github.com/DeoMatiz/x39ctl"
# или
pip install "x39ctl[hardware] @ git+https://github.com/DeoMatiz/x39ctl"
# вместе с графическим интерфейсом
pip install "x39ctl[hardware,gui] @ git+https://github.com/DeoMatiz/x39ctl"
```

Linux: см. [docs/linux.md](docs/linux.md) (udev-правило для доступа к `/dev/hidraw*`).

## Быстрый старт

```bash
x39ctl info
x39ctl dpi stage 3
x39ctl dpi set 1 200
x39ctl dpi set 5 16000
x39ctl dpi set 2 800 1600

x39ctl led set breathing '#FF6600' -b 7 -s 5
x39ctl led mode rainbow
x39ctl led off
x39ctl led on lime
x39ctl led palette red green blue yellow magenta

x39ctl preset save my-mouse.json
x39ctl preset apply my-mouse.json

x39ctl macro list                          # слоты и текущие привязки кнопок
x39ctl macro set 3 1:1:0 1:1:1             # записать в слот 3 два сырых события
x39ctl macro bind s5 3 --loops 2           # боковая кнопка с цифрой 5 запускает слот 3 дважды
x39ctl macro set 4 --from-msmacro combo.MSMACRO --bind s5
x39ctl macro unbind s5                     # вернуть этой боковой кнопке заводскую функцию
x39ctl macro apply                         # повторно отправить карты, подсветку и макросы
x39ctl macro backup                        # JSON со всеми картами и слотами
```

Каждая запись карты кнопок адресуется токеном: `main:1`/`m1` … `main:6`/`m6` (левая,
правая, средняя, DPI, две дополнительные), `side:1`/`s1` … `side:12`/`s12` (кнопки с
цифрами `1..9`, `0`, `+`, `-`) и `extra:1`/`e1`, `extra:2`/`e2`. Можно использовать и
канонические ID `1..20` (`7..18` — боковые кнопки, поэтому `11` — это боковая кнопка с
цифрой `5`). Боковая кнопка с цифрой `5` — это `s5` (`side:5`, смещение 106 в payload),
а **не** основная `5` (`m5`) — отдельная запись `8A`, связанная с DPI, которую нельзя
перезаписывать. Подробнее — в [docs/protocol.md](docs/protocol.md#profile-maps).

## Графический интерфейс

```bash
x39ctl gui              # также: x39ctl-gui или python -m x39ctl gui
x39ctl --dry-run gui    # только чтение, без записи в мышь
```

<p align="center">
  <img src="docs/assets/gui-overview.png" alt="x39ctl GUI — вкладка «Обзор»" width="820">
</p>

Шесть вкладок: **Overview** (текущий профиль, DPI, подсветка и таблица всех профилей),
**DPI stages** (редактирование ступеней и выбор активной), **Lighting** (эффекты, цвет,
яркость, скорость и предпросмотр), **Macros & buttons** (20 аппаратных слотов макросов,
импорт `.MSMACRO`, привязка любой из 20 физических кнопок с повторами, возврат заводских
функций, apply и бэкап),
**Presets & backups** (сохранение и восстановление пресетов и бэкапов),
**Settings & about** (сведения об устройстве, dry-run, ссылки).
Подробнее — в [README.md](README.md#gui) и на скриншотах в `docs/assets/`.

## Python

```python
from x39ctl import Mouse

with Mouse() as mouse:
    mouse.dpi.set_active_stage(3)
    mouse.dpi.set_stage(1, 200)
    mouse.led.set(mode="breathing", color="#FF6600", brightness=7, speed=5)
```

## Документация

- [README.md](README.md) — полное описание на английском.
- [docs/protocol.md](docs/protocol.md) — протокол HID, адреса, кодирование DPI, LED,
  карт кнопок и макросов.
- [docs/api.md](docs/api.md) — Python API.
- [docs/roadmap.md](docs/roadmap.md) — планы.
- [CONTRIBUTING.md](CONTRIBUTING.md) — как помочь проекту.

## Безопасность

Перед каждой записью сохраняется бэкап в `~/.x39ctl/backups`. Все записи проверяются
чтением. В прошивке активная ступень DPI хранится как индекс 0–4; API и CLI используют
нумерацию 1–5 и преобразуют значение автоматически, поэтому некорректное `5` на провод не
попадёт. Карты кнопок изменяются по схеме «прочитать-изменить-записать»: меняются только
4 байта выбранной кнопки, а `unbind` возвращает заводскую функцию. Закройте фирменную
утилиту перед использованием `x39ctl` — она держит устройство открытым и может перезаписать
настройки. Сохраните удачные настройки:

```bash
x39ctl preset save good.json
x39ctl macro backup
```

## Лицензия

MIT. См. [LICENSE](LICENSE).