import type { ModelConfig } from "../../shared/api/types";
import { BindexIcon } from "../../shared/ui/BindexIcon";

type ModelSelectorProps = {
  models?: ModelConfig;
  value: string;
  onChange: (value: string) => void;
  isLoading?: boolean;
};

export function ModelSelector({ models, value, onChange, isLoading = false }: ModelSelectorProps) {
  const options = models?.allowed_models ?? (value ? [value] : []);

  return (
    <label className="flex h-10 items-center gap-2 rounded-lg border border-bindex-border bg-white px-3 text-sm text-bindex-ink shadow-sm transition hover:border-bindex-sky/50">
      <BindexIcon name="ai" className="h-4 w-4 text-bindex-action" />
      <span className="sr-only">Modelo</span>
      <select
        className="min-w-0 bg-transparent text-sm font-semibold text-bindex-ink outline-none"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        disabled={isLoading || options.length === 0}
      >
        {options.length === 0 ? (
          <option value="">Cargando modelos</option>
        ) : (
          options.map((model) => (
            <option key={model} value={model}>
              {model}
            </option>
          ))
        )}
      </select>
    </label>
  );
}
