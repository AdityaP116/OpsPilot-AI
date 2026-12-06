import React from "react";
import { AlertCircle, Inbox } from "lucide-react";
import { cn } from "@/lib/utils";

export function Card({
  className,
  children,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn(
        "rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)]",
        className,
      )}
      {...props}
    >
      {children}
    </div>
  );
}

export function EmptyState({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  return (
    <Card className="flex flex-col items-center justify-center p-8 text-center">
      <Inbox className="mb-2 h-6 w-6 text-[var(--text-muted)]" aria-hidden="true" />
      <div className="font-bold text-[var(--text-primary)]">{title}</div>
      <p className="mt-1 text-sm text-[var(--text-muted)]">{description}</p>
    </Card>
  );
}

export function ErrorState({ message }: { message: string }) {
  return (
    <Card
      role="alert"
      className="flex items-start gap-2.5 border-[var(--state-failed)] p-4 text-[var(--state-failed)]"
    >
      <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
      <span>{message}</span>
    </Card>
  );
}
