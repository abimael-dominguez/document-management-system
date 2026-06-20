import { SendHorizontal } from "lucide-react";

type BindexMarkProps = {
  className?: string;
};

export function BindexMark({ className = "h-6 w-6" }: BindexMarkProps) {
  return <SendHorizontal aria-hidden="true" className={`inline-block shrink-0 ${className}`} strokeWidth={2.4} />;
}
