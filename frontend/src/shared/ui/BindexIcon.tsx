import {
  ArrowUp,
  BarChart3,
  BookOpen,
  Bookmark,
  Bot,
  CircleStop,
  Database,
  FileText,
  Fingerprint,
  FolderTree,
  Hash,
  KeyRound,
  Keyboard,
  List,
  ListFilter,
  LockKeyhole,
  RefreshCw,
  Search,
  SendHorizontal,
  Settings,
  ShieldCheck,
  Sparkles,
  Square,
  TriangleAlert,
  UserRound,
  type LucideIcon,
} from "lucide-react";

export type BindexIconName =
  | "ai"
  | "mark"
  | "automatic-access"
  | "bookmark-filled"
  | "configuration"
  | "database"
  | "document"
  | "filter"
  | "fingerprint"
  | "folder"
  | "graphics"
  | "hashtag"
  | "keyboard"
  | "list-view"
  | "lock"
  | "my-profile"
  | "open-book"
  | "privacy-and-data"
  | "search"
  | "sign-and-review"
  | "stop-filled"
  | "unique-key"
  | "up-arrow"
  | "update"
  | "warning";

type BindexIconProps = {
  name: BindexIconName;
  className?: string;
};

const iconsByName: Record<BindexIconName, LucideIcon> = {
  ai: Sparkles,
  mark: SendHorizontal,
  "automatic-access": ShieldCheck,
  "bookmark-filled": Bookmark,
  configuration: Settings,
  database: Database,
  document: FileText,
  filter: ListFilter,
  fingerprint: Fingerprint,
  folder: FolderTree,
  graphics: BarChart3,
  hashtag: Hash,
  keyboard: Keyboard,
  "list-view": List,
  lock: LockKeyhole,
  "my-profile": UserRound,
  "open-book": BookOpen,
  "privacy-and-data": ShieldCheck,
  search: Search,
  "sign-and-review": Bot,
  "stop-filled": CircleStop,
  "unique-key": KeyRound,
  "up-arrow": ArrowUp,
  update: RefreshCw,
  warning: TriangleAlert,
};

export function BindexIcon({ name, className = "h-4 w-4" }: BindexIconProps) {
  const Icon = iconsByName[name] ?? Square;
  return <Icon aria-hidden="true" className={className} strokeWidth={2} />;
}
