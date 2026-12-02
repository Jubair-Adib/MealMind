/** Client-side checks mirror the API rules for fast feedback; the API remains authoritative. */
export const PASSWORD_MIN = 10;
export const PASSWORD_MAX = 128;

const EMAIL_RE =
  /^[^@\s]{1,64}@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$/;

export function emailError(email: string): string | undefined {
  const value = email.trim();
  if (!value) return "Enter your email address.";
  if (value.length > 254 || !EMAIL_RE.test(value)) return "Enter a valid email address.";
  return undefined;
}

export function newPasswordError(password: string, email = ""): string | undefined {
  if (password.length < PASSWORD_MIN) return `Use at least ${PASSWORD_MIN} characters.`;
  if (password.length > PASSWORD_MAX) return `Use at most ${PASSWORD_MAX} characters.`;
  if (!password.trim()) return "Password must not be only spaces.";
  if (email && password.trim().toLowerCase() === email.trim().toLowerCase()) {
    return "Password must not be your email address.";
  }
  return undefined;
}

export function displayNameError(name: string): string | undefined {
  const value = name.trim();
  if (value.length < 2 || value.length > 80) return "Use 2–80 characters.";
  return undefined;
}

export function admissionSessionError(value: string): string | undefined {
  if (!/^\d{4}-\d{2}$/.test(value)) return "Use the format YYYY-YY, e.g. 2022-23.";
  return undefined;
}

export type FieldErrors = Record<string, string | undefined>;

export function hasErrors(errors: FieldErrors): boolean {
  return Object.values(errors).some(Boolean);
}
