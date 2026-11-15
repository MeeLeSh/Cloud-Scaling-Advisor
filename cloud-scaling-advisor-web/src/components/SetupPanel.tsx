import { type DragEvent, type ReactNode, useRef, useState } from "react";
import { colorOf, derive, money, number } from "../format";
import type { ModelInfo, Settings } from "../types";

interface Props {
  models: ModelInfo[];
  settings: Settings;
  onSettings: (settings: Settings) => void;
  file: File | null;
  onFile: (file: File | null) => void;
  loading: boolean;
  onRun: () => void;
}

export function SetupPanel({ models, settings, onSettings, file, onFile, loading, onRun }: Props) {
  const set = <K extends keyof Settings>(key: K, value: Settings[K]) =>
    onSettings({ ...settings, [key]: value });

  const toggleModel = (name: string) =>
    set(
      "models",
      settings.models.includes(name)
        ? settings.models.filter((m) => m !== name)
        : // порядок как в списке моделей, а не как нажимали
          models.map((m) => m.name).filter((m) => m === name || settings.models.includes(m)),
    );

  const derived = derive(settings);
  const numbersValid = [
    settings.train_days > 0,
    settings.cpu_price_per_hour >= 0,
    settings.ram_price_per_hour >= 0,
    settings.pod_cpu > 0,
    settings.pod_ram_gb > 0,
    settings.node_cpu > 0,
    settings.node_ram_gb > 0,
  ].every(Boolean);
  const podFits = !numbersValid || derived.podsPerNode >= 1;
  const hint = !file
    ? "Выберите файл с телеметрией"
    : settings.models.length === 0
      ? "Отметьте хотя бы одну модель"
      : !numbersValid
        ? "Проверьте числа в параметрах"
        : !podFits
          ? "Под не помещается на узел: уменьшите под или увеличьте узел"
          : null;

  return (
    <aside className="rail">
      <header className="rail-head">
        <h1>Cloud Scaling Advisor</h1>
        <p>Сколько стоит сервис при разных способах масштабирования</p>
      </header>

      <form
        className="rail-form"
        onSubmit={(event) => {
          event.preventDefault();
          if (!hint) onRun();
        }}
      >
        <fieldset>
          <legend>Телеметрия сервиса</legend>
          <FileDrop file={file} onFile={onFile} />
          <Field label="Суток на обучение" note="Остальное — тест, по нему считаются затраты">
            <NumberInput value={settings.train_days} min={1} step={1} onChange={(v) => set("train_days", v)} />
          </Field>
        </fieldset>

        <fieldset>
          <legend>Модели</legend>
          {models.map((model) => (
            <label key={model.name} className="check">
              <input
                type="checkbox"
                checked={settings.models.includes(model.name)}
                onChange={() => toggleModel(model.name)}
              />
              <span className="swatch" style={{ background: colorOf(model.name) }} />
              <span>
                <span className="check-title">{model.title}</span>
                <span className="check-note">{model.description}</span>
              </span>
            </label>
          ))}
          <p className="note">Идеал (оракул) считается всегда: с ним сравниваются остальные.</p>
        </fieldset>

        <fieldset>
          <legend>Тариф облака</legend>
          <div className="row">
            <Field label="1 vCPU, за час">
              <NumberInput value={settings.cpu_price_per_hour} min={0} step={0.01} onChange={(v) => set("cpu_price_per_hour", v)} />
            </Field>
            <Field label="1 ГБ памяти, за час">
              <NumberInput value={settings.ram_price_per_hour} min={0} step={0.01} onChange={(v) => set("ram_price_per_hour", v)} />
            </Field>
          </div>
          <Field label="Валюта">
            <select value={settings.currency} onChange={(e) => set("currency", e.target.value)}>
              <option value="RUB">₽ рубль</option>
              <option value="USD">$ доллар</option>
              <option value="EUR">€ евро</option>
            </select>
          </Field>
          <p className="note">По умолчанию — Yandex Cloud, платформа Ice Lake.</p>
        </fieldset>

        <fieldset>
          <legend>Под и узел</legend>
          <div className="row">
            <Field label="Под заказывает, vCPU">
              <NumberInput value={settings.pod_cpu} min={0.05} step={0.05} onChange={(v) => set("pod_cpu", v)} />
            </Field>
            <Field label="Под заказывает, ГБ">
              <NumberInput value={settings.pod_ram_gb} min={0.1} step={0.1} onChange={(v) => set("pod_ram_gb", v)} />
            </Field>
          </div>
          <div className="row">
            <Field label="Узел, vCPU">
              <NumberInput value={settings.node_cpu} min={1} step={1} onChange={(v) => set("node_cpu", v)} />
            </Field>
            <Field label="Узел, ГБ">
              <NumberInput value={settings.node_ram_gb} min={1} step={1} onChange={(v) => set("node_ram_gb", v)} />
            </Field>
          </div>
          {numbersValid && (
            <dl className="derived" aria-live="polite">
              <div>
                <dt>Узел стоит</dt>
                <dd>{money2(derived.nodePrice, settings.currency)} в час</dd>
              </div>
              <div>
                <dt>Под стоит</dt>
                <dd>{money2(derived.podPrice, settings.currency)} в час</dd>
              </div>
              <div>
                <dt>На узле помещается</dt>
                <dd>{podFits ? `подов: ${number(derived.podsPerNode)}` : "под не помещается"}</dd>
              </div>
            </dl>
          )}
        </fieldset>

        <div className="rail-action">
          <button type="submit" className="run" disabled={loading || hint !== null}>
            {loading ? "Считаем…" : "Рассчитать затраты"}
          </button>
          {hint && <p className="note">{hint}</p>}
        </div>
      </form>
    </aside>
  );
}

/** Цена с копейками: тарифы за час — маленькие числа. */
function money2(value: number, currency: string) {
  return money(value, currency, 2);
}

function Field({ label, note, children }: { label: string; note?: string; children: ReactNode }) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      {children}
      {note && <span className="note">{note}</span>}
    </label>
  );
}

function NumberInput(props: { value: number; min: number; step: number; onChange: (value: number) => void }) {
  return (
    <input
      type="number"
      inputMode="decimal"
      value={Number.isNaN(props.value) ? "" : props.value}
      min={props.min}
      step={props.step}
      onChange={(event) => props.onChange(event.target.valueAsNumber)}
    />
  );
}

function FileDrop({ file, onFile }: { file: File | null; onFile: (file: File | null) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);

  function drop(event: DragEvent) {
    event.preventDefault();
    setOver(false);
    const dropped = event.dataTransfer.files[0];
    if (dropped) onFile(dropped);
  }

  return (
    <div
      className={`drop${over ? " drop-over" : ""}${file ? " drop-filled" : ""}`}
      onDragOver={(event) => {
        event.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={drop}
    >
      <input
        ref={input}
        type="file"
        accept=".parquet"
        className="visually-hidden"
        id="dataset"
        onChange={(event) => onFile(event.target.files?.[0] ?? null)}
      />
      {file ? (
        <>
          <span className="drop-name">{file.name}</span>
          <span className="note">{(file.size / 1024).toLocaleString("ru-RU", { maximumFractionDigits: 0 })} КБ</span>
          <label htmlFor="dataset" className="drop-button">Выбрать другой файл</label>
        </>
      ) : (
        <>
          <span>Перетащите сюда файл .parquet</span>
          <label htmlFor="dataset" className="drop-button">Выбрать файл</label>
        </>
      )}
    </div>
  );
}
