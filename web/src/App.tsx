import { Suspense, lazy, useCallback, useEffect, useMemo, useState } from "react";
import { Navigate, Route, HashRouter as Router, Routes } from "react-router-dom";

import { Ask } from "./citizen/Ask";
import { HelperSignup } from "./citizen/HelperSignup";
import { HelperTasks } from "./citizen/HelperTasks";
import { Home } from "./citizen/Home";
import { Info } from "./citizen/Info";
import { LanguagePick } from "./citizen/LanguagePick";
import { Notices } from "./citizen/Notices";
import { ReportNeed } from "./citizen/ReportNeed";
import { Welcome } from "./citizen/Welcome";
import { I18nContext, dirOf, loadDict, saveLang, savedLang, type Dict, type Lang } from "./lib/i18n";
import { startQueueWorker } from "./lib/queue";

// The staff dashboard is a separate chunk: a resident's phone never loads it.
const StaffApp = lazy(() => import("./staff/StaffApp"));

export default function App() {
  const [lang, setLangState] = useState<Lang | null>(savedLang());
  const [dict, setDict] = useState<Dict>({});

  useEffect(() => startQueueWorker(), []);

  useEffect(() => {
    const active = lang ?? "de";
    void loadDict(active).then(setDict);
    document.documentElement.lang = active;
    document.documentElement.dir = dirOf(active);
  }, [lang]);

  const setLang = useCallback((next: Lang) => {
    saveLang(next);
    setLangState(next);
  }, []);

  const value = useMemo(
    () => ({
      lang: lang ?? "de",
      dict,
      t: (key: string, fallback?: string) => dict[key] ?? fallback ?? key,
      setLang,
    }),
    [lang, dict, setLang],
  );

  return (
    <I18nContext.Provider value={value}>
      <Router>
        <Routes>
          <Route path="/welcome" element={<Welcome />} />
          <Route path="/language" element={<LanguagePick />} />
          <Route
            path="/"
            element={lang ? <Home /> : <Navigate to="/language" replace />}
          />
          <Route path="/ask" element={<Ask />} />
          <Route path="/need" element={<ReportNeed />} />
          <Route path="/helper" element={<HelperSignup />} />
          <Route path="/helper/tasks" element={<HelperTasks />} />
          <Route path="/helper/:code" element={<HelperTasks />} />
          <Route path="/notices" element={<Notices />} />
          <Route path="/info" element={<Info />} />
          <Route
            path="/staff/*"
            element={
              <Suspense fallback={<p className="p-6 text-lg">Lade Leitstelle …</p>}>
                <StaffApp />
              </Suspense>
            }
          />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Router>
    </I18nContext.Provider>
  );
}
