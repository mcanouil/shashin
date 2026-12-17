#!/usr/bin/env bash
#
# shashin skill tests.
#
# Run from the repository root:
#
#     skills/shashin/tests/run.sh
#
# Every test runs offline. The tests read the files that the skill ships.
#
# @license MIT
# @copyright 2026 Mickaël Canouil
# @author Mickaël Canouil

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
readonly SKILL_DIR="${SCRIPT_DIR}/.."

passed=0
failed=0

check() {
	local ok="$1" description="$2" detail="${3:-}"
	if [[ "${ok}" == "yes" ]]; then
		passed=$((passed + 1))
		printf 'ok   %s\n' "${description}"
	else
		failed=$((failed + 1))
		printf 'FAIL %s\n' "${description}"
		if [[ -n "${detail}" ]]; then
			printf '     %s\n' "${detail}"
		fi
	fi
}

# yes when the file holds exactly count matches of the fixed string.
count_is() {
	local file="$1" needle="$2" count="$3" found
	found="$(grep -oF -- "${needle}" "${file}" 2>/dev/null | wc -l | tr -d ' ')" || found=0
	[[ "${found}" == "${count}" ]] && echo yes || echo no
}

test_pin_is_one_version_line() {
	local pin="${SKILL_DIR}/scripts/pin" lines value
	lines="$(wc -l <"${pin}" 2>/dev/null | tr -d ' ')" || lines=0
	value="$(cat "${pin}" 2>/dev/null)" || value=""
	if [[ "${lines}" -le 1 && "${value}" =~ ^v?[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
		check yes "pin holds one version and no other text"
	else
		check no "pin holds one version and no other text" "got '${value}' on ${lines} lines"
	fi
}

test_capture_template_has_one_pin_slot() {
	local file="${SKILL_DIR}/scripts/capture.sh.tmpl"
	check "$(count_is "${file}" '@PIN@' 1)" "capture.sh.tmpl has exactly one @PIN@ slot"
	check "$(count_is "${file}" 'set -euo pipefail' 1)" "capture.sh.tmpl sets strict mode"
}

test_manifest_template_slots() {
	local file="${SKILL_DIR}/scripts/shashin.yml.tmpl"
	check "$(count_is "${file}" '@BASE_PATH@' 1)" "shashin.yml.tmpl has exactly one @BASE_PATH@ slot"
	check "$(count_is "${file}" 'version: 1' 1)" "shashin.yml.tmpl declares manifest version 1"
}

test_sample_templates() {
	local render="${SKILL_DIR}/scripts/render-samples.sh.tmpl" samples="${SKILL_DIR}/scripts/samples-quarto.yml.tmpl"
	check "$(count_is "${render}" 'set -euo pipefail' 1)" "render-samples.sh.tmpl sets strict mode"
	check "$(count_is "${render}" '@license %%license%%' 1)" "render-samples.sh.tmpl has a licence slot in its header"
	check "$(count_is "${samples}" 'type: default' 1)" "samples-quarto.yml.tmpl is a default project"
	check "$(count_is "${samples}" 'author: "%%author%%"' 1)" "samples-quarto.yml.tmpl has an author slot"
	check "$([[ -f "${SKILL_DIR}/references/showcase.md" ]] && echo yes || echo no)" "the showcase reference exists"
}

# Run render-samples.sh from the template in a fixture docs/ tree, with a stub
# quarto that writes the sample output. $1 is the manifest, $2 the page text,
# and the rest are environment assignments. Prints the exit status and the log.
render_fixture() {
	local manifest="$1" page="$2" root docs
	shift 2
	root="$(mktemp -d)"
	docs="${root}/docs"
	mkdir -p "${docs}/_scripts" "${docs}/_samples" "${root}/bin"
	sed -e 's|%%license%%|MIT|; s|%%year%%|2026|; s|%%author%%|Test|' "${SKILL_DIR}/scripts/render-samples.sh.tmpl" >"${docs}/_scripts/render-samples.sh"
	chmod +x "${docs}/_scripts/render-samples.sh"
	printf '%b' "${manifest}" >"${docs}/shashin.yml"
	printf '%s\n' "${page}" >"${docs}/index.qmd"
	cat >"${root}/bin/quarto" <<'STUB'
#!/usr/bin/env bash
mkdir -p "$2/_output"
printf '<html>%s</html>' "${STUB_BODY-quarto-color-alternate}" >"$2/_output/sample.html"
STUB
	chmod +x "${root}/bin/quarto"
	local status=0 log
	log="$(env "$@" PATH="${root}/bin:${PATH}" "${docs}/_scripts/render-samples.sh" 2>&1)" || status=$?
	rm -rf "${root}"
	printf '%s\n%s\n' "${status}" "${log}"
}

test_render_samples_checks() {
	local shot='  - name: sample-html-light\n    source: _output/sample.html\n    kind: html\n'
	local page='![Light](assets/gallery/sample-html-light.png)'
	local out

	out="$(render_fixture "shots:\n${shot}" "${page}" CAPTURING=1)"
	check "$([[ "$(head -n1 <<<"${out}")" == 0 ]] && echo yes || echo no)" "render-samples passes when a page shows every shot" "${out}"

	out="$(render_fixture "shots:\n${shot}" "${page}")"
	check "$(grep -qF 'sample-html-light has no png file' <<<"${out}" && echo yes || echo no)" "render-samples names a shot with no image"

	out="$(render_fixture "shots:\n${shot}  - name: sample-html-dark\n    source: _output/missing.html\n    kind: html\n" "${page}" CAPTURING=1)"
	check "$(grep -qF 'sample-html-dark: the render has no html file _output/missing.html' <<<"${out}" && echo yes || echo no)" "render-samples names a source that the render did not produce"

	out="$(render_fixture "shots:\n  - name: lone-dark\n    source: _output/sample.html\n    kind: html\n" "![x](assets/gallery/lone-dark.png)" CAPTURING=1)"
	check "$(grep -qF 'no shot named lone-light' <<<"${out}" && echo yes || echo no)" "render-samples names a dark shot with no light sibling"

	out="$(render_fixture "shots:\n${shot}" "no picture here" CAPTURING=1)"
	check "$(grep -qF 'shot sample-html-light is shown by no page' <<<"${out}" && echo yes || echo no)" "render-samples names a shot that no page shows"

	out="$(render_fixture "shots:\n${shot}" "${page}
![x](assets/gallery/ghost.png)" CAPTURING=1)"
	check "$(grep -qF 'no shot named ghost in docs/shashin.yml' <<<"${out}" && echo yes || echo no)" "render-samples names a page that shows an unknown shot"

	out="$(render_fixture "shots:\n  - name: pair-light\n    source: _output/sample.html\n    kind: html\n  - name: pair-dark\n    source: _output/sample.html\n    kind: html\n" "![a](assets/gallery/pair-light.png) ![b](assets/gallery/pair-dark.png)" CAPTURING=1 STUB_BODY=plain)"
	check "$(grep -qF 'pair-dark: _output/sample.html has no dark theme' <<<"${out}" && echo yes || echo no)" "render-samples names a dark shot whose sample has no dark theme"

	out="$(render_fixture "shots:\n${shot}" "${page}" CAPTURING=1 SITE_THEME=quarto-color-alternate)"
	check "$(grep -qF 'picked up quarto-color-alternate' <<<"${out}" && echo yes || echo no)" "render-samples fails when a sample carries the site theme"
}

test_skill_document() {
	local file="${SKILL_DIR}/SKILL.md" lines
	lines="$(wc -l <"${file}" 2>/dev/null | tr -d ' ')" || lines=999
	if [[ "${lines}" -lt 120 ]]; then
		check yes "SKILL.md is under 120 lines"
	else
		check no "SKILL.md is under 120 lines" "${lines} lines"
	fi
	check "$(count_is "${file}" 'name: shashin' 1)" "SKILL.md front matter names the skill"
}

test_pin_is_one_version_line
test_capture_template_has_one_pin_slot
test_manifest_template_slots
test_sample_templates
test_render_samples_checks
test_skill_document

printf '\n%d passed, %d failed\n' "${passed}" "${failed}"
[[ "${failed}" -eq 0 ]]
