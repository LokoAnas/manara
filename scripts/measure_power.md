# Measuring the real battery runtime (WP8)

`RUNTIME_PERF_MIN` and `RUNTIME_SAVER_MIN` in `.env` are shown on the dashboard.
Until they come from this measurement the UI labels them **Schätzung**
(estimate). Do not quote estimated numbers in the pitch as measured ones.

## Procedure, per mode

1. Charge to 100 %, unplug, close everything except the Brain and one browser.
2. Note the battery percentage (`pmset -g batt` on macOS, `upower -i` on Linux,
   `WMIC PATH Win32_Battery Get EstimatedChargeRemaining` on Windows).
3. Force the mode on the dashboard (Stromversorgung → *Sparmodus erzwingen*,
   or set `POWER_SAVER_THRESHOLD=100` and unplug).
4. Run a representative load for **10 minutes**:

   ```bash
   brain/.venv/bin/python - <<'PY'
   import time, httpx
   QUESTIONS = [
       ("de", "Ist das Leitungswasser trinkbar?"),
       ("ar", "هل ماء الصنبور صالح للشرب؟"),
       ("tr", "Elektrik ne zaman gelecek?"),
       ("uk", "Де можна зарядити телефон?"),
   ]
   end = time.time() + 600
   n = 0
   with httpx.Client(base_url="http://localhost:8080", timeout=120) as c:
       while time.time() < end:
           lang, text = QUESTIONS[n % len(QUESTIONS)]
           c.post("/api/ask", json={"text": text, "lang": lang})
           n += 1
   print(n, "questions in 10 minutes")
   PY
   ```

5. Note the percentage again. Then:

   ```
   drop_per_minute = (start - end) / 10
   runtime_minutes = start / drop_per_minute        # from a full battery
   ```

6. Put the number in `.env` and set `RUNTIME_MEASURED_ON=YYYY-MM-DD`. The UI
   then labels it **gemessen** with that date.

## Record the results here

| Date | Machine | Mode | Model | Start % | End % | Questions | Runtime from 100 % |
|---|---|---|---|---|---|---|---|
|  |  | performance |  |  |  |  |  |
|  |  | saver |  |  |  |  |  |

Also note the average answer latency from the dashboard top bar for each mode —
that pair of numbers (runtime **and** latency) is the honest trade-off to show.
