# Customer Validator — README (اصلاح‌شده)

## این بسته چیست؟
ماژول `license/` برای **سمت مشتری** — اعتبارسنجی و فعال‌سازی لایسنس.

## نصب
```bash
pip install -r requirements.txt
```

## اصلاحات انجام‌شده
1. **`public.pem`** — کلید عمومی واقعی جایگزین placeholder شد
2. **`validator.py`** — حذف کد تکراری developer mode و `print()` های debug
3. **`private.pem` حذف شد** — نباید در بسته مشتری باشد
4. **`license.dat` ناقص حذف شد** — فایل نمونه قبلی ساختار اشتباه داشت

## ساختار لایسنس صحیح (license.dat)
```json
{
  "version": 1,
  "payload": {
    "ciphertext": "...",
    "nonce": "..."
  },
  "signature": "..."
}
```

## استفاده در پروژه
پوشه `license/` را داخل `project/` قرار دهید:
```
project/
  license/
    validator.py
    public.pem
    ...
```

## تست
```python
from license.validator import validate_license
result = validate_license()
print(result.is_valid, result.message)
```
