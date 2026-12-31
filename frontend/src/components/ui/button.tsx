import type { ComponentProps } from "react";

const base =
  "inline-flex items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-50";

const variants = {
  primary: "bg-accent text-on-accent enabled:hover:bg-accent-bright [a&]:hover:bg-accent-bright",
  secondary:
    "border border-line-strong bg-raised text-text enabled:hover:bg-hover [a&]:hover:bg-hover",
};

/** Styles for a button, also usable on links. */
export function buttonClass(variant: keyof typeof variants, extra = ""): string {
  return `${base} ${variants[variant]} ${extra}`;
}

export function Button({
  variant = "primary",
  className,
  ...props
}: ComponentProps<"button"> & { variant?: keyof typeof variants }) {
  return <button type="button" className={buttonClass(variant, className)} {...props} />;
}

/** A square button that shows only an icon, so it needs a label. */
export function IconButton({
  label,
  className = "",
  ...props
}: ComponentProps<"button"> & { label: string }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      className={`grid size-9 shrink-0 place-items-center rounded-lg text-muted transition-colors hover:bg-hover hover:text-text ${className}`}
      {...props}
    />
  );
}
