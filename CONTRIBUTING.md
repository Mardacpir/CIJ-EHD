# Contributing / مشارکت

## English

Issues and pull requests are welcome. Please keep reports specific and reproducible:

1. State the OS, Python version, and versions of NumPy, SciPy and Matplotlib.
2. Include the exact command you ran and the full error output.
3. For numerical discrepancies, report the expected and observed values together with
   the affected file in `results/`.

Before changing numerical inputs or code:

- Run `make reproduce` and `make verify` from the repository root. `make reproduce`
  is deterministic and must pass all 22 checks in `results/verification.csv`.
- If any archived file changes, regenerate `MANIFEST.sha256` and confirm with
  `sha256sum -c MANIFEST.sha256`.
- If you change the nominal configuration (`config/baseline.json`) or the physical
  model, the prose and numbers in `documents/` and the field bundle in
  `simulators/field-data.js` must be reviewed and updated as well.
- LaTeX sources use relative figure paths (`../figures/`); keep them relative so that
  `make documents` works on any machine.

By contributing, you agree that code contributions are licensed under MIT and
documentation/data contributions under CC BY 4.0 (see [LICENSE](LICENSE)).

## فارسی

گزارش مشکل و درخواست تغییر (pull request) خوشآمد است. لطفاً هنگام گزارش، نسخهٔ سیستم‌عامل، پایتون و کتابخانه‌ها، فرمان اجراشده و خروجی کامل خطا را ذکر کنید و برای اختلاف‌های عددی، مقدار مورد انتظار و مقدار مشاهده‌شده را با نام فایل مربوط در `results/` همراه کنید.

پیش از تغییر ورودی‌های عددی یا کد:

- از ریشهٔ مخزن `make reproduce` و `make verify` را اجرا کنید. اجرای مجدد قطعی است و باید هر ۲۲ کنترل در `results/verification.csv` را بگذراند.
- اگر فایل آرشیوشده‌ای تغییر کرد، `MANIFEST.sha256` را بازتولید کنید و با `sha256sum -c MANIFEST.sha256` تأیید نمایید.
- تغییر تنظیمات اسمی (`config/baseline.json`) یا مدل فیزیکی مستلزم بازبینی متن و اعداد `documents/` و میدان بسته‌بندی‌شده در `simulators/field-data.js` است.
- مسیر شکل‌ها در منابع لاتک نسبی (`../figures/`) است؛ آن را مطلق نکنید تا `make documents` بر روی هر دستگاه کار کند.

با مشارکت، می‌پذیرید که سهم کد تحت MIT و سهم اسناد و داده تحت CC BY 4.0 باشد ([LICENSE](LICENSE)).
