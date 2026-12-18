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
- автоматические бэкапы, проверка записи чтением, `--dry-run`;
- CLI `x39ctl` и Python API;
- графическое приложение на PySide6: обзор, редактор DPI, подсветка, пресеты и бэкапы.

Запланировано: poll rate, переназначение кнопок, макросы, системный трей, автопрофили.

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
```

## Графический интерфейс

```bash
x39ctl gui              # также: x39ctl-gui или python -m x39ctl gui
x39ctl --dry-run gui    # только чтение, без записи в мышь
```

<p align="center">
  <img src="docs/assets/gui-overview.png" alt="x39ctl GUI — вкладка «Обзор»" width="820">
</p>

Пять вкладок: **Overview** (текущий профиль, DPI, подсветка и таблица всех профилей),
**DPI stages** (редактирование ступеней и выбор активной), **Lighting** (эффекты, цвет,
яркость, скорость и предпросмотр), **Presets & backups** (сохранение и восстановление
пресетов и бэкапов), **Settings & about** (сведения об устройстве, dry-run, ссылки).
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
- [docs/protocol.md](docs/protocol.md) — протокол HID, адреса, кодирование DPI и LED.
- [docs/api.md](docs/api.md) — Python API.
- [docs/roadmap.md](docs/roadmap.md) — планы.
- [CONTRIBUTING.md](CONTRIBUTING.md) — как помочь проекту.

## Безопасность

Перед каждой записью сохраняется бэкап в `~/.x39ctl/backups`. Все записи проверяются
чтением. В прошивке активная ступень DPI хранится как индекс 0–4; API и CLI используют
нумерацию 1–5 и преобразуют значение автоматически, поэтому некорректное `5` на провод не
попадёт. Закройте фирменную утилиту перед использованием `x39ctl` — она держит устройство
открытым и может перезаписать настройки. Сохраните удачный пресет:

```bash
x39ctl preset save good.json
```

## Лицензия

MIT. См. [LICENSE](LICENSE).