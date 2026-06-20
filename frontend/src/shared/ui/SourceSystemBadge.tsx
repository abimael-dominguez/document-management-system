import type { ComponentType, SVGProps } from "react";
import {
  AppWindow,
  Archive,
  Cloud,
  CloudUpload,
  Database,
  FileStack,
  FileUp,
  FolderOpen,
  HardDrive,
  Server,
} from "lucide-react";

type SourceSystemMeta = {
  label: string;
  shortLabel: string;
  Icon: ComponentType<SVGProps<SVGSVGElement>>;
  className: string;
};

const sourceSystemMeta: Record<string, SourceSystemMeta> = {
  GOOGLE_DRIVE: {
    label: "Google Drive",
    shortLabel: "Drive",
    Icon: Cloud,
    className: "border-blue-200 bg-blue-50 text-blue-700",
  },
  OPENTEXT: {
    label: "OpenText",
    shortLabel: "OpenText",
    Icon: Archive,
    className: "border-slate-200 bg-slate-50 text-slate-700",
  },
  CORE_DOCUMENTS: {
    label: "Core Documents",
    shortLabel: "Core Docs",
    Icon: Database,
    className: "border-bindex-sky/40 bg-bindex-sky/10 text-bindex-core",
  },
  APP_ENGINE_CMS: {
    label: "App Engine CMS",
    shortLabel: "CMS",
    Icon: AppWindow,
    className: "border-violet-200 bg-violet-50 text-violet-700",
  },
  SHAREPOINT: {
    label: "SharePoint",
    shortLabel: "SharePoint",
    Icon: FolderOpen,
    className: "border-cyan-200 bg-cyan-50 text-cyan-700",
  },
  GCS: {
    label: "Google Cloud Storage",
    shortLabel: "GCS",
    Icon: CloudUpload,
    className: "border-sky-200 bg-sky-50 text-sky-700",
  },
  S3: {
    label: "Amazon S3",
    shortLabel: "S3",
    Icon: Server,
    className: "border-orange-200 bg-orange-50 text-orange-700",
  },
  MANUAL_UPLOAD: {
    label: "Manual upload",
    shortLabel: "Manual",
    Icon: FileUp,
    className: "border-amber-200 bg-amber-50 text-amber-700",
  },
  UNKNOWN: {
    label: "Origen desconocido",
    shortLabel: "Origen",
    Icon: HardDrive,
    className: "border-bindex-border bg-bindex-light text-bindex-grayText",
  },
};

type SourceSystemBadgeProps = {
  sourceSystem?: string | null;
  size?: "compact" | "full";
  className?: string;
};

export function SourceSystemBadge({ sourceSystem, size = "compact", className = "" }: SourceSystemBadgeProps) {
  const normalizedSourceSystem = sourceSystem?.trim().toUpperCase() || "UNKNOWN";
  const meta = sourceSystemMeta[normalizedSourceSystem] ?? {
    label: formatSourceSystem(sourceSystem),
    shortLabel: formatSourceSystem(sourceSystem),
    Icon: FileStack,
    className: "border-bindex-border bg-bindex-light text-bindex-grayText",
  };
  const Icon = meta.Icon;
  const label = size === "full" ? meta.label : meta.shortLabel;

  return (
    <span
      className={`inline-flex h-6 max-w-full items-center gap-1.5 rounded-md border px-2 text-[11px] font-bold ${meta.className} ${className}`}
      title={meta.label}
      aria-label={`Origen: ${meta.label}`}
    >
      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span className="truncate">{label}</span>
    </span>
  );
}

function formatSourceSystem(sourceSystem?: string | null) {
  if (!sourceSystem) {
    return "Origen";
  }
  return sourceSystem
    .split("_")
    .filter(Boolean)
    .map((part) => `${part.slice(0, 1).toUpperCase()}${part.slice(1).toLowerCase()}`)
    .join(" ");
}
