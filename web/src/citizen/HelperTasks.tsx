import { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";

import { api } from "../lib/api";
import { useI18n } from "../lib/i18n";
import { PrimaryButton, URGENCY_COLOR, inputClass } from "../components/ui";
import { Shell } from "../components/Shell";

type Task = {
  task_id: number;
  status: string;
  need_code: string;
  need_summary: string;
  address: string | null;
  floor: string | null;
  urgency: string;
  route_order: number | null;
  reason: string | null;
};

export function HelperTasks() {
  const { t } = useI18n();
  const navigate = useNavigate();
  const params = useParams();
  const [code, setCode] = useState(params.code ?? localStorage.getItem("lf.helper") ?? "");
  const [tasks, setTasks] = useState<Task[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (value: string) => {
    if (!value) return;
    try {
      const data = await api.get<{ tasks: Task[] }>(`/api/helpers/${encodeURIComponent(value)}/tasks`);
      setTasks(data.tasks);
      setError(null);
    } catch (err) {
      setError((err as Error).message);
    }
  }, []);

  useEffect(() => {
    if (!code) return;
    void load(code);
    const timer = setInterval(() => void load(code), 15000);
    return () => clearInterval(timer);
  }, [code, load]);

  const setStatus = async (taskId: number, status: string) => {
    await api.post(`/api/tasks/${taskId}/status`, { public_code: code, status });
    void load(code);
  };

  if (!params.code && !tasks) {
    return (
      <Shell title={t("helper.my_tasks")} back>
        <div className="space-y-4 p-4">
          <label className="block text-lg font-bold">{t("helper.code_prompt")}</label>
          <input
            className={`${inputClass} tnum text-2xl`}
            placeholder="H-0007"
            value={code}
            onChange={(e) => setCode(e.target.value.toUpperCase())}
          />
          {error ? <p className="border-[3px] border-alarm bg-paper p-3 font-bold">{error}</p> : null}
          <PrimaryButton tone="signal" onClick={() => void load(code)}>{t("common.next")}</PrimaryButton>
        </div>
      </Shell>
    );
  }

  return (
    <Shell title={t("helper.my_tasks")} back>
      <div className="space-y-4 p-4">
        <p className="tnum text-base font-bold text-muted">{code}</p>
        {tasks && tasks.length === 0 ? (
          <p className="border-[3px] border-ink bg-paper p-4 text-lg">{t("helper.no_tasks")}</p>
        ) : null}
        {(tasks ?? []).map((task) => (
          <article key={task.task_id} className="flex border-[3px] border-ink bg-paper">
            <span className="stripe" style={{ background: URGENCY_COLOR[task.urgency] }} aria-hidden />
            <div className="min-w-0 flex-1 p-3">
              <p className="flex items-center gap-2 text-base font-bold text-muted">
                <span className="tnum">{task.need_code}</span>
                <span>· {t(`task.urgency_${task.urgency}`)}</span>
                {task.route_order ? <span className="tnum">· {t("task.order")} {task.route_order}</span> : null}
              </p>
              <p className="mt-1 text-xl font-bold leading-snug">{task.need_summary}</p>
              <p className="mt-1 text-lg">
                {task.address}
                {task.floor ? `, ${task.floor}` : ""}
              </p>
              {task.reason ? <p className="mt-1 text-base text-muted">{task.reason}</p> : null}
              <div className="mt-3 grid grid-cols-3 gap-2">
                <button
                  className="min-h-[56px] border-[3px] border-ink bg-paper font-bold"
                  onClick={() => void setStatus(task.task_id, "accepted")}
                >
                  {t("task.accept")}
                </button>
                <button
                  className="min-h-[56px] font-bold text-white"
                  style={{ background: "var(--color-go)" }}
                  onClick={() => void setStatus(task.task_id, "done")}
                >
                  {t("task.done")}
                </button>
                <button
                  className="min-h-[56px] border-[3px] border-ink bg-paper font-bold"
                  onClick={() => void setStatus(task.task_id, "declined")}
                >
                  {t("task.cant")}
                </button>
              </div>
            </div>
          </article>
        ))}
        <button className="min-h-[52px] w-full font-bold text-muted" onClick={() => navigate("/")}>
          {t("common.back")}
        </button>
      </div>
    </Shell>
  );
}
