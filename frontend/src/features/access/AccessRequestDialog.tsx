import { useMemo, useState } from "react";
import { Loader2, X } from "lucide-react";
import { useMutation } from "@tanstack/react-query";

import { formatDocumentDate, getDocumentDisplayName } from "../../domain/documents";
import { createAccessRequest } from "../../shared/api/bindexApi";
import { ApiClientError } from "../../shared/api/client";
import type { AccessRequest, DocumentResult } from "../../shared/api/types";
import { BindexIcon } from "../../shared/ui/BindexIcon";
import { StatusPill } from "../../shared/ui/StatusPill";

type AccessRequestDialogProps = {
  document: DocumentResult;
  personId: string;
  onClose: () => void;
  onApproved: (request: AccessRequest) => void;
};

const durationOptions = [
  { label: "1 hora", hours: 1 },
  { label: "1 día", hours: 24 },
  { label: "1 semana", hours: 168 },
  { label: "1 mes", hours: 720 },
];

export function AccessRequestDialog({ document, personId, onClose, onApproved }: AccessRequestDialogProps) {
  const [reason, setReason] = useState("");
  const [durationHours, setDurationHours] = useState(24);
  const trimmedReason = reason.trim();
  const canSubmit = trimmedReason.length >= 12;
  const selectedDuration = durationOptions.find((option) => option.hours === durationHours) ?? durationOptions[1];
  const securityFacts = useMemo(
    () => [
      document.sensitivity_level ? `Sensibilidad ${document.sensitivity_level}` : null,
      document.compliance_policy ? `Compliance ${document.compliance_policy}` : null,
      document.department_name ?? document.department_id ? `Área ${document.department_name ?? document.department_id}` : null,
    ].filter(Boolean),
    [document.compliance_policy, document.department_id, document.department_name, document.sensitivity_level],
  );

  const mutation = useMutation({
    mutationFn: () =>
      createAccessRequest(document.doc_id, personId.trim(), {
        reason: trimmedReason,
        duration_hours: durationHours,
        requested_access_level: "READ",
        override_type: "JUSTIFIED_ACCESS_REQUEST",
      }),
    onSuccess: onApproved,
  });

  const error = mutation.error instanceof ApiClientError ? mutation.error : null;

  return (
    <div
      className="fixed inset-0 z-[70] flex items-end justify-center bg-bindex-navy/40 p-3 backdrop-blur-[1px] sm:items-center sm:p-5"
      role="dialog"
      aria-modal="true"
      aria-labelledby="access-request-title"
      data-tour-id="access-request-dialog"
    >
      <div className="max-h-[92vh] w-full max-w-xl overflow-y-auto rounded-lg border border-bindex-border bg-white shadow-2xl">
        <div className="flex items-start justify-between gap-3 border-b border-bindex-border px-5 py-4">
          <div className="min-w-0">
            <p className="text-xs font-black uppercase tracking-normal text-bindex-grayText">Acceso temporal</p>
            <h2 id="access-request-title" className="mt-1 truncate text-lg font-black text-bindex-navy">
              {getDocumentDisplayName(document)}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-bindex-border text-bindex-grayText transition hover:border-bindex-sky hover:text-bindex-core focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-bindex-sky"
            aria-label="Cerrar solicitud"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-5 px-5 py-5">
          <section className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800">
            <div className="flex items-center gap-2 font-black">
              <BindexIcon name="lock" className="h-4 w-4" />
              Documento bloqueado
            </div>
            <p className="mt-2 leading-6">
              La solicitud registra quién pidió acceso, por qué, durante cuánto tiempo y qué override activó la
              autorización.
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
              <StatusPill tone="red">READ temporal</StatusPill>
              <StatusPill tone="neutral">{selectedDuration.label}</StatusPill>
              {document.version ? <StatusPill tone="neutral">Versión {document.version}</StatusPill> : null}
              {securityFacts.map((fact) => (
                <StatusPill key={fact} tone="neutral">
                  {fact}
                </StatusPill>
              ))}
            </div>
          </section>

          <label className="block">
            <span className="text-sm font-black text-bindex-navy">Justificación</span>
            <textarea
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              className="mt-2 min-h-28 w-full resize-y rounded-lg border border-bindex-border px-3 py-3 text-sm font-semibold text-bindex-ink outline-none transition focus:border-bindex-sky focus:ring-2 focus:ring-bindex-sky/30"
              maxLength={1000}
              placeholder="Ej. Necesito revisar este documento para validar comisiones de la propuesta comercial."
            />
            <span className="mt-1 block text-xs font-semibold text-bindex-grayText">
              {trimmedReason.length}/1000 · mínimo 12 caracteres
            </span>
          </label>

          <div>
            <p className="text-sm font-black text-bindex-navy">Vigencia</p>
            <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
              {durationOptions.map((option) => {
                const isSelected = option.hours === durationHours;
                return (
                  <button
                    key={option.hours}
                    type="button"
                    onClick={() => setDurationHours(option.hours)}
                    className={`min-h-10 rounded-lg border px-3 text-sm font-black transition focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-bindex-sky ${
                      isSelected
                        ? "border-bindex-sky bg-bindex-sky/10 text-bindex-core"
                        : "border-bindex-border bg-white text-bindex-grayText hover:border-bindex-sky hover:text-bindex-core"
                    }`}
                  >
                    {option.label}
                  </button>
                );
              })}
            </div>
          </div>

          {error ? (
            <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm font-semibold text-red-800">
              No se pudo crear la solicitud. HTTP {error.status} · {error.detail}
            </div>
          ) : null}

          {mutation.data ? (
            <div className="rounded-lg border border-green-200 bg-green-50 p-3 text-sm font-semibold text-green-800">
              Acceso activo hasta {formatDocumentDate(mutation.data.valid_until)} · audit {mutation.data.audit_id}
            </div>
          ) : null}
        </div>

        <div className="flex flex-col-reverse gap-2 border-t border-bindex-border px-5 py-4 sm:flex-row sm:justify-end">
          <button
            type="button"
            onClick={onClose}
            className="min-h-10 rounded-lg border border-bindex-border bg-white px-4 text-sm font-black text-bindex-grayText transition hover:border-bindex-sky hover:text-bindex-core"
          >
            Cancelar
          </button>
          <button
            type="button"
            onClick={() => mutation.mutate()}
            disabled={!canSubmit || mutation.isPending}
            className="inline-flex min-h-10 items-center justify-center gap-2 rounded-lg border border-red-200 bg-red-700 px-4 text-sm font-black text-white transition hover:bg-red-800 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {mutation.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <BindexIcon name="automatic-access" className="h-4 w-4" />}
            Solicitar y activar acceso
          </button>
        </div>
      </div>
    </div>
  );
}
