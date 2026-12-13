import type { ButtonHTMLAttributes } from "react";

const KINDS = {
  primary: "bg-blue text-white hover:bg-blue-deep active:scale-[0.98]",
  success: "bg-green text-white hover:opacity-90 active:scale-[0.98]",
  outline: "border border-border text-ink hover:bg-pale active:scale-[0.98]",
  danger: "border border-red-mid bg-red-pale text-red hover:bg-red/10 active:scale-[0.98]",
  quiet: "text-blue underline-offset-2 hover:underline",
} as const;

type Props = ButtonHTMLAttributes<HTMLButtonElement> & { kind?: keyof typeof KINDS };

export function Button({ kind = "primary", className = "", type = "button", ...rest }: Props) {
  return (
    <button
      type={type}
      className={`min-h-11 rounded-xl px-4 font-medium transition-all duration-150 disabled:opacity-50 ${KINDS[kind]} ${className}`}
      {...rest}
    />
  );
}
