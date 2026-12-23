# CIJ-EHD — Charged-drop deflection in a guarded continuous inkjet head

[![Verify](https://github.com/mardacpir/CIJ-EHD/actions/workflows/verify.yml/badge.svg)](https://github.com/mardacpir/CIJ-EHD/actions/workflows/verify.yml)
[![License: MIT + CC BY 4.0](https://img.shields.io/badge/license-MIT%20%2B%20CC%20BY%204.0-blue.svg)](LICENSE)

An educational, reproducible numerical study and an interactive browser simulator of
electrostatic deflection of charged drops in a continuous inkjet (CIJ) head with
grounded guards. The applied two-dimensional field of the finite-length electrodes is
solved by finite differences; a three-dimensional slit Green function evaluates the
forces from real drops and their induced charge on the walls at every step; drop
charge represents the space charge. The liquid–gas interface, satellite formation, and
the gas flow around the drop train are not resolved. Relaxation tests, the Rayleigh
limit, and the Rayleigh–Plateau growth rate delimit the spherical-drop approximation.

The English educational review (explicitly labelled a **non-research educational
article**) is [manuscript.pdf](documents/manuscript.pdf), and the Persian technical
report is [technical-fa.pdf](documents/technical-fa.pdf); editable LaTeX sources for
both are in `documents/`.

> **فارسی:** [ادامهٔ متن فارسی در پایین همین صفحه](#نسخه-فارسی)

## Repository contents

| Path | Contents |
|---|---|
| `documents/` | English review and Persian technical report, PDF + LaTeX sources |
| `src/` | `model.py` (field, Green force, flight, train), `study.py` (numerical study), `figures.py` (plots), `check.py` (22 verification checks) |
| `config/baseline.json` | Nominal geometry, electrical and fluid parameters (SI units) |
| `figures/` | Figures 1–7, each as vector PDF and 320 dpi PNG |
| `results/` | All numerical tables, `field_unit.npz`, `summary.json`, and 2048 Monte Carlo samples |
| `reference/` | Transcription of Ikegawa et al. (2014) Table 1, publisher link, BibTeX library |
| `simulators/` | Standalone browser simulators (`index.html`, general and project modes) |
| `MANIFEST.sha256` | SHA-256 checksums of the archived files |
| `CITATION.cff` | GitHub-recognised citation metadata |
| `LICENSE` | MIT for code/simulators, CC BY 4.0 for documents/figures/results |
| `.github/workflows/` | `verify.yml` (CI) and `pages.yml` (GitHub Pages deployment of `simulators/`) |

## Quick start

The numerical environment needs no commercial solver, external mesh data, or LaTeX in
order to reproduce the tables and figures. The archived outputs were produced with
Python 3.12.3, NumPy 1.26.4, SciPy 1.11.4 and Matplotlib 3.6.3 on Linux (system
packages). With pinned binary wheels, Python 3.11 is recommended:

```sh
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
make reproduce PYTHON=python
```

`make reproduce` runs `src/study.py`, `src/figures.py` and `src/check.py` (~1 minute)
and reproduces the archived results deterministically. On Ubuntu 24.04 the equivalent
system packages can be used instead:

```sh
sudo apt install python3-numpy python3-scipy python3-matplotlib make
make reproduce PYTHON=/usr/bin/python3
```

To check the archived data without rerunning the full sweep (about 1 second, 22 checks):

```sh
make verify
sha256sum -c MANIFEST.sha256
```

To rebuild the PDFs from LaTeX you need XeLaTeX, `latexmk`, BibTeX, IEEEtran and the
fonts listed in the Persian section below:

```sh
make documents
```

## Interactive simulator

Open [simulators/index.html](simulators/index.html) directly in a browser — no
installation required. Two modes are available: a general parallel-plate CIJ model
with adjustable parameters, and the project's finite-difference field with conductor
images and Schiller–Naumann drag. Playback, pause, rewind, scrubbing and parameter
reset are supported; the lower plot shows the final landing position of each drop.
The project mode is bundled with a field downsampled from the 25 µm grid to 50 µm and
is limited to the nominal geometry of this study.

A live version is available at **<https://mardacpir.github.io/CIJ-EHD/>** (deployed
from `simulators/` on every push by `.github/workflows/pages.yml`; to host it
elsewhere, enable **Settings → Pages → Build and deployment → GitHub Actions** or
serve the `simulators/` folder with any static web server).

## Model conventions and scope

- [config/baseline.json](config/baseline.json) uses metres and coulombs. `voltage` is
  the absolute potential difference between the charging electrode and the jet; drop
  charge sign is explicit and independent. Feed pressure follows from speed and the
  discharge coefficient.
- [results/parameters.csv](results/parameters.csv) lists nominal values, units, sweep
  ranges and random-input bounds; dependent bounds were derived from volume
  conservation.
- [src/model.py](src/model.py) solves Laplace's equation, interpolates the field,
  evaluates the slit Green force and integrates flight and drop trains. Coordinates
  start at pinch-off, the drop starts at the channel midplane with positive \(x\)
  velocity, gravity points along negative \(y\), and the target at \(x = 0.015\) m is
  an observation/exit plane only.
- `results/field_unit.npz` contains `x_m`, `y_m`, `phi_per_volt`, `ex_per_m` and
  `ey_per_m` on an \((x, y)\) grid. Potential is normalised by the applied voltage;
  multiply field arrays by the voltage in volts to obtain V/m. Extrapolating outside
  the grid or crossing a wall is not valid in the flight model.
- In [src/study.py](src/study.py), two 25-drop patterns start from an empty channel;
  41- and 57-member trains were also run for train-length checks. Four substeps per
  period and 12 image pairs per family are used. Monte Carlo uses 2048 independent
  draws with seed 314159 and volume closure.
- The independent speed sweep holds radius fixed, whereas simultaneous sampling
  recomputes the radius for each speed and frequency; this distinction matters when
  interpreting speed sensitivity.
- The experimental comparison concerns **drop diameter** in published camera data.
  Impact data for the same geometry were not available; no endpoint measurement is
  inferred from that table.

## Reproducibility and license

`MANIFEST.sha256` covers every file in the repository except itself; verify the
archive with `sha256sum -c MANIFEST.sha256`. Code and browser simulators are under
the MIT License; documents, figures and numerical results are under CC BY 4.0 — see
[LICENSE](LICENSE). Please cite this repository using the metadata in
[CITATION.cff](CITATION.cff). Contributions and issue reports are welcome; see
[CONTRIBUTING.md](CONTRIBUTING.md).

---

<a id="نسخه-فارسی"></a>

# CIJ-EHD | انحراف قطره‌های باردار در چاپ جوهرافشان پیوسته

مقالهٔ آموزشی و مروری انگلیسی به قلم علی اکبر غفوری (دانشکدهٔ فیزیک دانشگاه تهران) در [manuscript.pdf](documents/manuscript.pdf) و گزارش فنی فارسی در [technical-fa.pdf](documents/technical-fa.pdf) قرار دارند. هر دو، یازده بخش خواسته‌شده را به‌ترتیب پوشش می‌دهند. منابع قابل ویرایش لاتک در همان پوشه‌اند. ([بخش انگلیسی بالا](#cij-ehd--charged-drop-deflection-in-a-guarded-continuous-inkjet-head))

مدل، میدان اعمالی دوبعدی الکترودهای محدود طولی و محافظ‌های هم‌سطح را با تفاضل محدود حل می‌کند. تابع گرین سه‌بعدی شکاف، نیروی بارهای حقیقی و القایی را در هر گام محاسبه می‌کند. بار فضایی با خود قطرات نمایش داده می‌شود. رابط مایع، تشکیل ماهواره و جریان گاز پیرامون قطار حل نشده‌اند. آزمون واهلش، حد ریلی و نرخ رشد ریلی–پلاتو دامنهٔ کاربرد تقریب قطرهٔ کروی را مشخص می‌کنند.

## اجرای مجدد

از ریشهٔ پروژه اجرا کنید. محیط عددی به کتابخانهٔ تجاری، دادهٔ شبکه یا ابزار لاتک نیاز ندارد. برای نصب اولیهٔ بسته‌ها از مخزن بسته، اتصال لازم است. اجرای مرجع با Python 3.12.3 روی لینوکس و بسته‌های سیستمی NumPy 1.26.4، SciPy 1.11.4 و Matplotlib 3.6.3 انجام شد.

در محیطی که این بسته‌ها را دارد:

~~~sh
make reproduce
~~~

روی اوبونتوی ۲۴٫۰۴ با مخازن همان انتشار، بسته‌های سیستم با نام‌های زیر موجودند. این مسیر از ساخت نسخهٔ قدیمی مت‌پلات‌لیب با پایتون ۳٫۱۲ جلوگیری می‌کند.

~~~sh
sudo apt install python3-numpy python3-scipy python3-matplotlib make
make reproduce PYTHON=/usr/bin/python3
~~~

برای نصب از PyPI با بسته‌های دودویی، Python 3.11 را می‌توان با نسخه‌های قفل‌شده به کار برد. محیط ۳٫۱۲٫۳ با بسته‌های توزیع لینوکس مبنای خروجی‌های همراه است.

~~~sh
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
make reproduce PYTHON=python
~~~

بدون make نیز می‌توان سه گام را اجرا کرد:

~~~sh
python3 src/study.py
python3 src/figures.py
python3 src/check.py
~~~

برای کنترل داده‌های موجود بدون اجرای مجدد پیمایش، از «make verify» استفاده کنید. این فرمان میدان را از فایل بار می‌کند، یک مسیر را از نو حل می‌کند، و ۲۲ کنترل را در [verification.csv](results/verification.csv) ثبت می‌کند. آستانه‌ها تلرانس آزمون پیاده‌سازی در تنظیمات مرجع هستند. نتیجهٔ مقایسه با قطر واقعی جداگانه در [external_check.csv](results/external_check.csv) آمده است.

## ساخت اسناد

~~~sh
make documents
~~~

این فرمان به XeLaTeX، latexmk، BibTeX و سبک IEEEtran نیاز دارد. نسخهٔ مرجع TeX Live 2025 با xepersian، bidi، fontspec، TeX Gyre Pagella/Heros، Amiri (فایل‌های بستهٔ amiri در TeX Live) و DejaVu Sans Mono است. مسیر تصویرها در هر دو منبع لاتک نسبی (`../figures/`) است تا ساخت اسناد بر روی هر دستگاه قابل‌حمل باشد. PDFهای آماده در بایگانی وجود دارند. متن اسناد نقطهٔ کار مرجع را گزارش می‌کند. پس از تغییر ورودی برای یک دستگاه جدید، متن و تفسیر اعداد نیز باید بازبینی شوند.

## قرارداد مدل و ورودی

- فایل [baseline.json](config/baseline.json) همهٔ طول‌ها را برحسب متر و بارها را برحسب کولن می‌گیرد. مقدار ولتاژ شارژ، قدر مطلق اختلاف الکترود شارژ و جت است. علامت بار قطره مستقل و صریح وارد می‌شود. فشار تغذیه از سرعت و ضریب تخلیه به دست می‌آید.
- [parameters.csv](results/parameters.csv) مقدار اسمی، واحد، بازهٔ پیمایش و حدود پشتیبانی ورودی‌های تصادفی را ثبت می‌کند. حدود وابسته با بقای حجم به‌دست آمده‌اند. مقدار یکسان در هر دو انتهای یک ستون بیانگر ثابت بودن کمیت در همان مطالعه است.
- [model.py](src/model.py) حل لاپلاس، درون‌یابی میدان، نیروی گرین، پرواز و قطار را پیاده می‌کند. مختصات از جدایش آغاز می‌شود. قطره در مرکز شکاف با سرعت مثبت در x شروع می‌کند. گرانش در راستای y منفی است. هدف در x = 0.015 m فقط صفحهٔ ثبت و خروج قطره است.
- «field_unit.npz» شامل x_m، y_m، phi_per_volt، ex_per_m و ey_per_m با ترتیب محور (x,y) است. پتانسیل به ولتاژ اعمالی نرمال شده، و میدان با ضرب در ولتاژ برحسب V/m به دست می‌آید. استفاده از میدان در خارج شبکه یا عبور از دیواره در مدل پرواز معتبر نیست.
- در [study.py](src/study.py)، دو الگو با ۲۵ قطره از کانال خالی آغاز می‌شوند. برای بررسی طول قطار، ۴۱ و ۵۷ عضو نیز اجرا شده است. در هر دوره چهار گام و برای هر خانوادهٔ بازتاب ۱۲ جفت تصویر به کار رفته است. در مونت‌کارلو ۲۰۴۸ نمونهٔ مستقل با بذر ۳۱۴۱۵۹ و بستار حجم وجود دارد.
- «train.csv» اندیس، بار، زمان رسیدن از آغاز کل قطار، زمان پرواز همان قطره، مکان عرضی و خطا نسبت به پرواز منفرد با بار یکسان را می‌دهد. میدان واکنش در حالت slit و فضای آزاد در حالت free محاسبه می‌شود. حالت alone فقط واکنش خودی دارد.
- در پیمایش مستقل سرعت، شعاع ثابت است. در نمونه‌گیری هم‌زمان، شعاع برای هر قطر، سرعت و فرکانس مجدداً محاسبه می‌شود. اختلاف تعریف این دو مطالعه در تفسیر حساسیت سرعت اهمیت دارد.

## نقشهٔ تحویل

| خروجی | محل و محتوا |
|---|---|
| مقاله و گزارش | documents/ شامل دو PDF و دو فایل TeX |
| کد و تنظیمات | src/، config/، requirements.txt، Makefile |
| شکل‌های ۱ تا ۷ | figures/، هر شکل یک PDF برداری و یک PNG با وضوح 320 dpi؛ نقشهٔ رنگی میدان در PDF شطرنجی و نوشته‌ها و خطوط برداری‌اند |
| جدول‌های شبیه‌سازی | results/، از جمله مسیرها، پیمایش، خطای نقطهٔ چاپ، صدک‌ها و ۲۰۴۸ ردیف ورودی و خروجی |
| میدان و شاخص‌های فیزیکی | results/field_unit.npz و results/summary.json |
| مقایسهٔ تجربی و منابع | reference/، شامل رونویسی جدول دوربین، نشانی صفحهٔ ناشر و library.bib |
| انتشار گیت هاب | LICENSE، CITATION.cff، CONTRIBUTING.md، .gitignore و .github/workflows/ |
| کنترل تحویل | MANIFEST.sha256، برای اجرای محلی دستور زیر |

~~~sh
sha256sum -c MANIFEST.sha256
~~~

هفت شکل به‌ترتیب میدان، مسیر، پاسخ کنترلی، قطار، عدم‌قطعیت، پایداری و صحت عددی را نشان می‌دهند. [گزارش فارسی](documents/technical-fa.pdf) برای هر شکل، معادلهٔ مبنا، تفسیر فیزیکی و حدود نتیجه را توضیح می‌دهد. شکل‌های بازتولیدشده از داده‌ها در [figures.py](src/figures.py) تعریف شده‌اند.

مقایسهٔ آزمایشگاهی مربوط به قطر یک قطره در دادهٔ منتشرشده است. دادهٔ برخورد همان هندسه در اختیار نبود.

## شبیه‌سازهای انیمیشنی

هر دو شبیه‌ساز در مرورگر معمولی و بدون نصب کتابخانه اجرا می‌شوند. برای اجرای حالت عمومی، [general.html](simulators/general.html) را باز کنید. برای اجرای مدل عددی پروژه، [project.html](simulators/project.html) را باز کنید. [صفحهٔ اصلی](simulators/index.html) به هر دو حالت دسترسی دارد.

در مدل عمومی می‌توان ولتاژ، بار، سرعت، فاصله و طول صفحات، قطر جت، فرکانس، تعداد و کد قطره‌ها را تغییر داد. میدان آن از تقریب صفحات موازی می‌آید و با تغییر خواص، قطره‌ها و جرمشان بر اساس بقای حجم جت بازحساب می‌شوند. مدل پروژه از میدان تفاضل محدود آرشیوشده، قانون شیلر–ناومان و جمع بار کولنی با تصویر صفحات استفاده می‌کند. محدودهٔ هندسهٔ مدل پروژه به نقطهٔ کار پروژه محدود است. کنترل‌های پخش، مکث، بازگشت، تعیین زمان و بازنشانی پارامترها در دسترس‌اند. با حرکت دادن نوار زمان می‌توان خود مسیر را بررسی کرد. نمودار پایینی مکان نهایی هر قطره را نشان می‌دهد. میدان رنگی مدل پروژه بر شبکهٔ اصلی ۲۵ میکرومتری نمونه‌برداری و با فاصلهٔ ۵۰ میکرومتر در شبیه‌ساز بسته‌بندی شده است.

نسخهٔ زندهٔ شبیه‌ساز در نشانی **<https://mardacpir.github.io/CIJ-EHD/>** در دسترس است (با هر پوش، کارگردان `pages.yml` پوشهٔ `simulators/` را به‌طور خودکار منتشر می‌کند). برای میزبانی در جای دیگر، در «Settings → Pages» منبع ساخت را «GitHub Actions» قرار دهید یا پوشهٔ `simulators/` را با هر سرویس‌دهندهٔ استاتیک ارائه کنید.

## لایسنس و استناد

کدها و شبیه‌سازهای مرورگری تحت **MIT** و اسناد، شکل‌ها و نتایج عددی تحت **CC BY 4.0**اند؛ جزئیات در [LICENSE](LICENSE) است. برای استناد از داده‌های [CITATION.cff](CITATION.cff) استفاده کنید. نحوهٔ مشارکت و گزارش مشکل در [CONTRIBUTING.md](CONTRIBUTING.md) آمده است.
