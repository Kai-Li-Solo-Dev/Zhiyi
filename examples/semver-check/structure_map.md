# semver-check Structure Map

## 1. Reference Structure
- **Reference Product**: **`dtolnay/semver`** (standard Rust SemVer crate; public crate structure & SemVer 2.0.0 spec).
- **Reference Layering**:
  1. **Version Value Type (`Version`)**: `major: u64, minor: u64, patch: u64` with `Ord`/`Eq` derivation.
  2. **Strict Parser (`parse`)**: splits `major.minor.patch`, rejects leading zeros (e.g. `01.2.3`), non-ASCII digits, or overflow, returning `Result<Version, Error>` with zero panics/`unwrap()`.
  3. **Comparator / Caret Matcher (`VersionReq`)**: evaluates caret (`^`) compatibility (`^1.2.3` -> `>=1.2.3, <2.0.0`; `^0.2.3` -> `>=0.2.3, <0.3.0`; `^0.0.3` -> `==0.0.3`).

## 2. Current Structure
- Fresh Rust project initialized via `zhiyi init-product` (`units/semver_core/`).

## 3. Target Structure
- **Keep**: `SemVer` value struct, strict zero-`unwrap()` parser, exact SemVer 2.0 caret (`^`) matcher, and latest-matching selector in pure `std` Rust.
- **Omit**: prerelease/build metadata and `serde` feature flags — zero external crates, single-file `rustc` compilation.
- **Concrete Dry-Run Trace (entry-function granularity)**:
  - Input: versions `["1.0.0", "1.4.2", "2.0.0"]`, caret min `"1.2.0"`.
  - `parse_semver("1.4.2")` -> splits on `.`, requires exactly 3 non-empty ASCII-digit parts with no leading zero (unless `"0"`), parses `u64` -> `Ok(SemVer { major: 1, minor: 4, patch: 2 })` (~16 lines, <=5 branches).
  - `satisfies_caret(ver, min)` -> returns `false` if `ver < min`; if `min.major > 0` checks `ver.major == min.major`; elif `min.minor > 0` checks `ver.major == 0 && ver.minor == min.minor`; else checks `ver == min` (~10 lines, <=4 branches).
  - `pick_latest_matching(&["1.0.0", "1.4.2", "2.0.0"], "1.2.0")` -> parses `min = parse_semver(caret_min)?`, parses every candidate with `parse_semver(v)?`, filters by `satisfies_caret`, returns `Ok(best)` -> `Ok(Some(SemVer { major: 1, minor: 4, patch: 2 }))` (~14 lines, <=4 branches).

## 4. Units
1. semver_core (lang: rust | deps: none): Pure SemVer 2.0 parsing, caret compatibility checking, and latest matching version selection (zero crates, zero unwrap)
