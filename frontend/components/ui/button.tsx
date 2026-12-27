import * as React from "react";
import { cn } from "@/lib/utils";

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "secondary" | "outline" | "ghost" | "danger";
  size?: "sm" | "md";
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant = "primary", size = "md", ...props }, ref) => {
    const variants: Record<NonNullable<ButtonProps["variant"]>, string> = {
      primary:
        "bg-emerald-600 text-white hover:bg-emerald-500 disabled:bg-emerald-900/50",
      secondary:
        "bg-zinc-800 text-zinc-100 hover:bg-zinc-700 disabled:bg-zinc-900",
      outline:
        "border border-zinc-700 bg-transparent text-zinc-200 hover:bg-zinc-900",
      ghost: "bg-transparent text-zinc-300 hover:bg-zinc-900 hover:text-white",
      danger:
        "bg-red-600/90 text-white hover:bg-red-500 disabled:bg-red-950/60",
    };

    const sizes: Record<NonNullable<ButtonProps["size"]>, string> = {
      sm: "px-2.5 py-1.5 text-xs",
      md: "px-4 py-2 text-sm",
    };

    return (
      <button
        ref={ref}
        className={cn(
          "inline-flex items-center justify-center gap-2 rounded-md font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500 disabled:cursor-not-allowed disabled:opacity-50",
          variants[variant],
          sizes[size],
          className
        )}
        {...props}
      />
    );
  }
);
Button.displayName = "Button";
