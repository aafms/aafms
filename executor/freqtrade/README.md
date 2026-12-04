# المنفّذ: freqtrade — S2BreakoutV1 (وضع dry-run)

**الحالة: تجريبي فقط. لم يُشغَّل على أي حساب. لا مفاتيح.**

## ما يفرضه الكود
- مركز واحد (`max_open_trades: 1`)، الأزواج BTC/USDT وETH/USDT فقط (`StaticPairList`)، Spot فقط.
- الكمية من المخاطرة: الأصغر من ٥ ريالات أو 0.5% من الصافي، مع الرسوم والانزلاق؛ تُتجاوز الصفقة إن كانت أصغر من الحد الأدنى للمنصة.
- وقف على المنصة (`stoploss_on_exchange`) عند سعر الإشارة − 2×ATR، لا يُبعد أبدًا.
- حد يومي ١٠ ريالات (يوم الرياض) وحد تراجع كلي ٣٠ ريالًا في `confirm_trade_entry`.
- رأس المال: `dry_run_wallet` = 266.67 USDT (= ١٬٠٠٠ ريال على ربط 3.75).

## ما لا يفرضه بعد
- الهدف يُدار من البوت (`custom_exit`) لا كأمر OCO على المنصة؛ إذا توقف البوت يبقى الوقف فقط.
- إعادة تفعيل القاطع الكلي تتطلب تعديل الكود/قاعدة البيانات؛ لا يوجد زر للمالك بعد.
- فصل مقتنيات المالك: **استخدم حسابًا فرعيًا مخصصًا في بايننس** — البوت يفترض أن كل رصيد USDT في الحساب للوكيل.
- تنبيهات Telegram معطلة حتى يضيف المالك رمز البوت في ملف أسرار محلي.

## التشغيل (على خادم المالك، لا في هذه الجلسة)
```bash
pip install freqtrade          # أو docker: freqtradeorg/freqtrade:stable
cd executor/freqtrade
freqtrade download-data -c config.dry-run.json --userdir user_data -t 4h 1d --days 400
freqtrade trade -c config.dry-run.json --userdir user_data      # dry-run: أوامر وهمية بأسعار حقيقية
```
للتحويل إلى LIVE لاحقًا: مفتاح API بصلاحية Spot فقط، بلا سحب، مقيّد بـ IP، في ملف `config.secrets.json` خارج git، و`"dry_run": false` — بقرار المالك فقط وبعد فترة dry-run.

## إعادة التحقق
`freqtrade backtesting -c config.dry-run.json --userdir user_data --timerange 20240101- --fee 0.001`
