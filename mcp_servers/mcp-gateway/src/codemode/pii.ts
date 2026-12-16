// ---------------------------------------------------------------------------
// PII placeholders.
//
// Code inside the sandbox works on real values (it has to, to join a Paylocity
// roster to KnowBe4 users by email). What goes back to the model is the
// execute result and the console output, and there names, emails, phone
// numbers and the like are swapped for placeholders such as [EMAIL_3]. The
// same value always gets the same placeholder for one user, so the model can
// still count, group and refer to people. When later code or an apply_writes
// plan carries a placeholder, the gateway swaps the real value back in before
// it runs, so the model never needs the value itself.
//
// Detection is deliberately simple and explainable: regular expressions for
// emails, phone numbers and US SSNs anywhere in a string, plus whole-value
// replacement for fields whose key names a person attribute (firstName,
// displayName, homeAddress, dateOfBirth, ...). A bare "name" key is not
// replaced: on devices, sites and tickets it is not a person.
// ---------------------------------------------------------------------------

export type PiiKind = "EMAIL" | "PHONE" | "SSN" | "NAME" | "ADDRESS" | "DOB";

const EMAIL_RE = /[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/g;
const SSN_RE = /\b\d{3}-\d{2}-\d{4}\b/g;
// US/NANP numbers with separators, optional +1 and extension. Requires a
// separator or parentheses so plain integers (IDs, counts) are left alone.
const PHONE_RE = /(?<![\w.])(?:\+?1[\s.-])?(?:\(\d{3}\)\s?|\d{3}[\s.-])\d{3}[\s.-]\d{4}(?:\s?(?:x|ext\.?)\s?\d{1,6})?(?![\w])/g;
const PLACEHOLDER_RE = /\[(EMAIL|PHONE|SSN|NAME|ADDRESS|DOB)_(\d+)\]/g;

// Normalized (lowercase, no separators) key names whose whole value is PII.
const KEY_KINDS: Array<[PiiKind, string[]]> = [
  [
    "NAME",
    [
      "firstname", "lastname", "middlename", "fullname", "displayname", "givenname", "surname", "familyname",
      "preferredname", "legalname", "nickname", "employeename", "contactname", "managername", "supervisorname",
      "personname", "ownername", "assigneename", "requestername", "approvername",
    ],
  ],
  [
    "EMAIL",
    ["email", "emailaddress", "workemail", "personalemail", "homeemail", "mail", "userprincipalname", "upn", "primaryemail"],
  ],
  [
    "PHONE",
    ["phone", "phonenumber", "mobile", "mobilephone", "cellphone", "homephone", "workphone", "businessphone", "telephone", "fax"],
  ],
  ["SSN", ["ssn", "socialsecuritynumber", "taxid", "sin", "nationalid"]],
  [
    "ADDRESS",
    ["address", "homeaddress", "streetaddress", "street", "address1", "address2", "addressline1", "addressline2", "mailingaddress"],
  ],
  ["DOB", ["dob", "dateofbirth", "birthdate", "birthday"]],
];

const KEY_INDEX = new Map<string, PiiKind>();
for (const [kind, keys] of KEY_KINDS) for (const k of keys) KEY_INDEX.set(k, kind);

function normKey(key: string): string {
  return key.toLowerCase().replace(/[^a-z0-9]/g, "");
}

export function kindOfKey(key: string): PiiKind | undefined {
  return KEY_INDEX.get(normKey(key));
}

// One vault per user: placeholders never resolve across users.
export class PiiVault {
  private readonly byValue = new Map<string, string>();
  private readonly byToken = new Map<string, string>();
  private readonly counters = new Map<PiiKind, number>();
  private readonly maxEntries: number;

  constructor(maxEntries = 50_000) {
    this.maxEntries = maxEntries;
  }

  get size(): number {
    return this.byToken.size;
  }

  placeholder(kind: PiiKind, value: string): string {
    const key = `${kind}\u0000${kind === "EMAIL" ? value.toLowerCase() : value}`;
    const known = this.byValue.get(key);
    if (known) return known;
    if (this.byToken.size >= this.maxEntries) {
      // Fail closed: past the cap the value is still hidden, just not reversible.
      return `[${kind}_REDACTED]`;
    }
    const n = (this.counters.get(kind) ?? 0) + 1;
    this.counters.set(kind, n);
    const token = `[${kind}_${n}]`;
    this.byValue.set(key, token);
    this.byToken.set(token, value);
    return token;
  }

  resolve(token: string): string | undefined {
    return this.byToken.get(token);
  }

  // Replace PII inside free text.
  tokenizeText(text: string): string {
    let out = text.replace(EMAIL_RE, (m) => this.placeholder("EMAIL", m));
    out = out.replace(SSN_RE, (m) => this.placeholder("SSN", m));
    out = out.replace(PHONE_RE, (m) => this.placeholder("PHONE", m));
    return out;
  }

  // Deep copy of a JSON value with PII replaced.
  tokenize(value: unknown, keyKind?: PiiKind): unknown {
    if (typeof value === "string") {
      // Network objects reuse "address" for IPs and hostnames; only text that
      // reads like a street address (has a space) counts as one.
      if (keyKind === "ADDRESS" && !/\s/.test(value.trim())) return this.tokenizeText(value);
      if (keyKind && value.trim() !== "") return this.placeholder(keyKind, value);
      return this.tokenizeText(value);
    }
    if (typeof value === "number" && keyKind && (keyKind === "PHONE" || keyKind === "SSN")) {
      return this.placeholder(keyKind, String(value));
    }
    if (Array.isArray(value)) return value.map((v) => this.tokenize(v, keyKind));
    if (value && typeof value === "object") {
      const out: Record<string, unknown> = {};
      for (const [k, v] of Object.entries(value as Record<string, unknown>)) {
        // A key holding a nested object (address: {street, city}) passes its
        // kind down to every string inside it.
        out[k] = this.tokenize(v, kindOfKey(k) ?? keyKind);
      }
      return out;
    }
    return value;
  }

  // Swap placeholders back to real values inside a JSON value (bridge
  // arguments, apply_writes plans). Unknown placeholders stay as they are.
  detokenize(value: unknown): unknown {
    if (typeof value === "string") return this.detokenizeText(value);
    if (Array.isArray(value)) return value.map((v) => this.detokenize(v));
    if (value && typeof value === "object") {
      const out: Record<string, unknown> = {};
      for (const [k, v] of Object.entries(value as Record<string, unknown>)) out[k] = this.detokenize(v);
      return out;
    }
    return value;
  }

  detokenizeText(text: string): string {
    return text.replace(PLACEHOLDER_RE, (m) => this.byToken.get(m) ?? m);
  }

  // Swap placeholders inside model-written source code. The value lands inside
  // a string literal, so it is escaped for any JavaScript quote style.
  detokenizeCode(code: string): string {
    return code.replace(PLACEHOLDER_RE, (m) => {
      const real = this.byToken.get(m);
      if (real === undefined) return m;
      return JSON.stringify(real)
        .slice(1, -1)
        .replace(/'/g, "\\'")
        .replace(/`/g, "\\`")
        .replace(/\$\{/g, "\\${");
    });
  }
}

// Vaults per user with an idle expiry, so placeholders stay stable across a
// working session but are not kept forever.
export class PiiVaults {
  private readonly vaults = new Map<string, { vault: PiiVault; lastUsed: number }>();
  private readonly idleMs: number;

  constructor(idleMs = 8 * 60 * 60 * 1000) {
    this.idleMs = idleMs;
  }

  for(userKey: string, now = Date.now()): PiiVault {
    for (const [k, v] of this.vaults) if (now - v.lastUsed > this.idleMs) this.vaults.delete(k);
    let entry = this.vaults.get(userKey);
    if (!entry) {
      entry = { vault: new PiiVault(), lastUsed: now };
      this.vaults.set(userKey, entry);
    }
    entry.lastUsed = now;
    return entry.vault;
  }
}
