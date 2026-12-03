import * as React from "react";

type ButtonVariant = "default" | "outline" | "ghost";
type ButtonProps = React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: ButtonVariant;
};

/** Source-owned shadcn-style primitive: small, accessible, and easy to theme. */
export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className = "", variant = "default", type = "button", ...props }, ref) => (
    <button
      ref={ref}
      type={type}
      data-slot="button"
      data-variant={variant}
      className={`ui-button ui-button-${variant} ${className}`.trim()}
      {...props}
    />
  ),
);
Button.displayName = "Button";
