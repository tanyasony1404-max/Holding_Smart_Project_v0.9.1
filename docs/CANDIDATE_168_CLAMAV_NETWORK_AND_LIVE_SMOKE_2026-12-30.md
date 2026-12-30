# Candidate168 — جداسازی شبکه ClamAV و فرمان smoke واقعی EICAR — 2026-12-30

## دامنه تغییر

- سرویس clamav فقط به شبکه اختصاصی malware_scan متصل می‌شود؛ سرویس holding-smart به شبکه پیش‌فرض برنامه و شبکه malware_scan متصل است. سایر سرویس‌ها در شبکه پیش‌فرض باقی می‌مانند و به daemon دسترسی مستقیم ندارند.
- پورت TCP/3310 همچنان روی host منتشر نمی‌شود. شبکه malware_scan عمداً internal نیست تا FreshClam بتواند signature database را به‌روزرسانی کند.
- اسکریپت python -m scripts.smoke_clamav_live ابتدا payload بی‌خطر را scan می‌کند و سپس امضای آزمایشی EICAR را از حافظه به ClamD می‌فرستد؛ هیچ فایل یا سندی ثبت نمی‌شود.
- اگر scanner اجباری نباشد، daemon در دسترس نباشد، payload پاک verdict پاک نگیرد یا EICAR تشخیص داده نشود، اسکریپت با exit code غیرصفر خاتمه می‌یابد.

## اجرای smoke واقعی

1. فایل .env معتبر و secretهای مستقل را مطابق راهنمای Compose تنظیم کنید.
2. سرویس‌ها را اجرا کنید: docker compose up -d clamav holding-smart.
3. کامل شدن signature database را در docker compose logs -f clamav بررسی کنید.
4. اجرا از کانتینر API: docker compose exec holding-smart python -m scripts.smoke_clamav_live.
5. فقط خروجی clean_sample=OK و eicar_test_signature=DETECTED اثبات smoke engine واقعی است. تست fake daemon جایگزین این اجرا نیست.

## آزمون‌های خودکار

- tests/test_clamav_compose_network.py عضویت شبکه و عدم انتشار پورت ClamAV را کنترل می‌کند.
- tests/test_clamd_live_smoke_script.py منطق smoke، الزام حالت required، تشخیص EICAR و fail-closed بودن خطای scanner را با fake scanner آزمون می‌کند.
- tests/test_malware_scan.py پروتکل INSTREAM و رفتار API از Candidate167 را حفظ می‌کند.

## محدودیت و وضعیت انتشار

در محیط authoring دسترسی به Docker daemon و موتور واقعی ClamAV فراهم نبود؛ بنابراین smoke واقعی EICAR هنوز اجرا و تأیید نشده است. پیکربندی شبکه و harness به‌تنهایی اثبات سلامت signature database، ظرفیت RAM، کارایی، false-positive، quarantine vault یا UAT سازمانی نیستند. فایل آلوده در Candidate167 رد و discard می‌شود؛ vault قرنطینه نگهداری هنوز پیاده نشده است. GO-LIVE = NO-GO.


## Exact-head CI live gate

The main CI test job now waits up to 15 minutes for a clean verdict from the ClamAV daemon over the private `malware_scan` network, then runs `python -m scripts.smoke_clamav_live` inside the API container. This exercises the real ClamAV image, loaded signature database, benign content and EICAR detection on the exact commit. The step fails the CI job if ClamAV is unavailable or EICAR is not detected. Its result is pending until the new exact-head Actions run completes.
