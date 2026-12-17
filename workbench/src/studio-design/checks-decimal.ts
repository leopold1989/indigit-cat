/**
 * Exact decimal arithmetic for the mass screen.
 * Values stay integer ratios of powers of ten. The 3 kg comparison never uses binary float.
 * Display rounding is a separate string and is not a decision input.
 */

export const MASS_LIMIT_KG = '3' as const;

export type Decimal = {
  readonly num: bigint;
  readonly den: bigint;
};

export type DecimalInterval = {
  readonly low: Decimal;
  readonly high: Decimal;
};

const DECIMAL_TEXT = /^(?:0|[1-9]\d*)(?:\.\d+)?$/;

function gcd(left: bigint, right: bigint): bigint {
  let a = left < 0n ? -left : left;
  let b = right < 0n ? -right : right;
  while (b !== 0n) {
    const next = a % b;
    a = b;
    b = next;
  }
  return a;
}

function reduce(num: bigint, den: bigint): Decimal {
  if (den <= 0n || num < 0n) {
    throw new Error('质量运算只接受非负有限小数。');
  }
  const divisor = gcd(num, den);
  return {num: num / divisor, den: den / divisor};
}

/** Accept an unsigned decimal string. Numbers, exponents, signs, and blank text are rejected. */
export function parseUnsignedDecimal(value: unknown): Decimal | null {
  if (typeof value !== 'string' || value.length === 0 || value.length > 80) return null;
  if (!DECIMAL_TEXT.test(value)) return null;
  const pieces = value.split('.');
  const whole = pieces[0];
  const frac = pieces[1] ?? '';
  if (whole === undefined) return null;
  return reduce(BigInt(whole + frac), 10n ** BigInt(frac.length));
}

/** Shortest unsigned decimal. Trailing zeros are removed. 3.0 and 3 are the same value. */
export function canonicalDecimal(value: Decimal): string {
  let den = value.den;
  let twos = 0;
  let fives = 0;
  while (den % 2n === 0n) {
    den /= 2n;
    twos += 1;
  }
  while (den % 5n === 0n) {
    den /= 5n;
    fives += 1;
  }
  if (den !== 1n || value.num < 0n) {
    throw new Error('精确十进制结果不是有限小数。不能改用二进制浮点。');
  }
  const scale = Math.max(twos, fives);
  const scaled = value.num * 2n ** BigInt(scale - twos) * 5n ** BigInt(scale - fives);
  const digits = scaled.toString().padStart(scale + 1, '0');
  const whole = digits.slice(0, digits.length - scale);
  const frac = digits.slice(digits.length - scale).replace(/0+$/, '');
  return frac.length === 0 ? whole : `${whole}.${frac}`;
}

export function addDecimal(left: Decimal, right: Decimal): Decimal {
  return reduce(left.num * right.den + right.num * left.den, left.den * right.den);
}

export function multiplyDecimal(left: Decimal, right: Decimal): Decimal {
  return reduce(left.num * right.num, left.den * right.den);
}

export function compareDecimal(left: Decimal, right: Decimal): -1 | 0 | 1 {
  const a = left.num * right.den;
  const b = right.num * left.den;
  if (a < b) return -1;
  if (a > b) return 1;
  return 0;
}

export function pointInterval(value: Decimal): DecimalInterval {
  return {low: value, high: value};
}

export function addInterval(left: DecimalInterval, right: DecimalInterval): DecimalInterval {
  return {
    low: addDecimal(left.low, right.low),
    high: addDecimal(left.high, right.high),
  };
}

/** Both ends are non-negative, so the product of the lower ends is the lower end. */
export function multiplyNonNegativeInterval(left: DecimalInterval, right: DecimalInterval): DecimalInterval {
  return {
    low: multiplyDecimal(left.low, right.low),
    high: multiplyDecimal(left.high, right.high),
  };
}

const MASS_LIMIT: Decimal = {num: 3n, den: 1n};

/**
 * ≤ 3 kg over the whole closed interval.
 * high ≤ 3 is met, low > 3 is not met, and a span across 3 is unknown.
 */
export function classifyAgainstMassLimit(low: Decimal, high: Decimal): 'met' | 'not-met' | 'unknown' | 'invalid' {
  if (compareDecimal(low, high) > 0) return 'invalid';
  if (compareDecimal(high, MASS_LIMIT) <= 0) return 'met';
  if (compareDecimal(low, MASS_LIMIT) > 0) return 'not-met';
  return 'unknown';
}

/** Point mass. Null when any term is not an unsigned decimal string. */
export function exactMassKg(volumeM3: string, densityKgPerM3: string, fastenerKg: string): string | null {
  const volume = parseUnsignedDecimal(volumeM3);
  const density = parseUnsignedDecimal(densityKgPerM3);
  const fastener = parseUnsignedDecimal(fastenerKg);
  if (!volume || !density || !fastener) return null;
  return canonicalDecimal(addDecimal(multiplyDecimal(volume, density), fastener));
}

/**
 * Display text only. Half up, away from zero for positive values.
 * Callers must not feed this string back into the limit decision.
 */
export function formatDisplayDecimal(exact: string, fractionDigits: number): string {
  const parsed = parseUnsignedDecimal(exact);
  if (!parsed) throw new Error('显示格式只接受精确十进制字符串。显示值不参与判定。');
  if (typeof fractionDigits !== 'number' || fractionDigits % 1 !== 0 || fractionDigits < 0 || fractionDigits > 9) {
    throw new Error('显示小数位必须是 0 到 9 的整数。显示值不参与判定。');
  }
  const scale = 10n ** BigInt(fractionDigits);
  const numer = parsed.num * scale;
  let quotient = numer / parsed.den;
  const remainder = numer % parsed.den;
  if (remainder * 2n >= parsed.den) quotient += 1n;
  const digits = quotient.toString().padStart(fractionDigits + 1, '0');
  if (fractionDigits === 0) return digits;
  const whole = digits.slice(0, digits.length - fractionDigits);
  const frac = digits.slice(digits.length - fractionDigits);
  return `${whole}.${frac}`;
}
