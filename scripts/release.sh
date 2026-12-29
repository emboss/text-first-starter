#!/usr/bin/env bash
# Release this repository. Copier sees the tag as soon as it reaches GitHub.
set -euo pipefail

repo=emboss/text-first-starter
url=https://github.com/$repo

die() {
    echo "release: $*" >&2
    exit 1
}

# Compare decimal strings without imposing a machine integer limit.
newer() {
    local left right i
    local IFS=.
    read -r -a left <<< "${1#v}"
    read -r -a right <<< "${2#v}"
    for i in 0 1 2; do
        if [[ ${#left[i]} != "${#right[i]}" ]]; then
            (( ${#left[i]} > ${#right[i]} ))
            return
        elif [[ ${left[i]} != "${right[i]}" ]]; then
            [[ ${left[i]} > ${right[i]} ]]
            return
        fi
    done
    return 1
}

check_origin() {
    case ${1%.git} in
        "$url"|"git@github.com:$repo"|"ssh://git@github.com/$repo") ;;
        *) die "Expected a single origin for $repo (fetch and push)." ;;
    esac
}

export LC_ALL=C
number='(0|[1-9][0-9]*)'
version="^v$number\.$number\.$number$"
tag=${1-}
[[ $tag =~ $version && ( $# == 1 || ( $# == 2 && $2 == --dry-run ) ) ]] ||
    die "Usage: $0 vMAJOR.MINOR.PATCH [--dry-run]"
ref=refs/tags/$tag
sha=$(git rev-parse --verify 'HEAD^{commit}')
[[ $(git rev-parse --is-shallow-repository) == false ]] || die "Fetch the full history and tags first."

if [[ $# == 1 ]]; then
    [[ $(git branch --show-current) == main ]] || die "Publish from main."
    status=$(git status --porcelain --untracked-files=normal)
    [[ -z $status ]] || die "Publish from a clean working tree."
    check_origin "$(git remote get-url --all origin)"
    check_origin "$(git remote get-url --push --all origin)"
    command -v gh >/dev/null || die "Install GitHub CLI (gh) to publish."
    git fetch --tags origin refs/heads/main || die "Could not fetch main and tags. Check for conflicting tags."
    [[ $(git rev-parse FETCH_HEAD) == "$sha" ]] || die "Push or update main first. HEAD differs from origin/main."
fi

if git show-ref --verify --quiet "$ref"; then
    [[ $(git cat-file -t "$ref") == tag ]] || die "$tag is a lightweight tag."
    [[ $(git rev-parse "$ref^{commit}") == "$sha" ]] || die "$tag points to a different commit."
fi

# Git's version sort and tag display both depend on local preferences.
previous=
tags=$(git for-each-ref --merged="$sha" --format='%(refname:strip=2)' refs/tags/)
while read -r candidate; do
    [[ $candidate =~ $version && $candidate != "$tag" ]] || continue
    if [[ -z $previous ]] || newer "$candidate" "$previous"; then
        previous=$candidate
    fi
done <<< "$tags"
[[ -n $previous ]] || die "No previous release tag found. Fetch the tags first."
newer "$tag" "$previous" || die "$tag must be newer than $previous."

commits=$(git log --reverse --topo-order --no-merges --no-show-signature --no-color --no-notes \
    --encoding=UTF-8 --format='%H %s' "refs/tags/$previous..$sha" --)
[[ -n $commits ]] || die "No new non-merge commits since $previous."

notes=$(
    printf '## Changes\n\n'
    while read -r hash subject; do
        printf -- '- %s ([%s](%s/commit/%s))\n' "$subject" "${hash:0:7}" "$url" "$hash"
    done <<< "$commits"
    printf '\n**Full changelog** [%s...%s](%s/compare/%s...%s)\n' "$previous" "$tag" "$url" "$previous" "$tag"
)
printf '%s\n' "$notes"
[[ $# == 1 ]] || exit 0

export GH_HOST=github.com
gh auth status --hostname "$GH_HOST" --active >/dev/null ||
    die "Could not verify GitHub authentication. Check your connection or run gh auth login --web."

run=$(gh run list --repo "$repo" --workflow test.yml --event push --branch main --commit "$sha" \
    --limit 1 --json status,conclusion,url --jq '.[] | "\(.status)/\(.conclusion) \(.url)"') ||
    die "Could not check GitHub Actions. Check your permissions and connection."
[[ -n $run ]] || die "No Tests push run found for $sha on main."
[[ $run == "completed/success "* ]] || die "Tests have not passed. $run"

# A successful, empty query means no release. A failed request must stop the release.
release=$(gh api --paginate "repos/$repo/releases" \
    --jq ".[] | select(.tag_name == \"$tag\") | if .draft then \"draft\" else .html_url end") ||
    die "Could not list releases. Check your permissions and connection."
[[ $release != draft ]] || die "A draft release for $tag already exists."

# Check the actual remote refs, including tags left behind by a previous attempt.
remote=$(git ls-remote --refs origin refs/heads/main 'refs/tags/*')
remote_tag=
remote_base=
main=
while read -r object name; do
    case $name in
        refs/heads/main) main=$object ;;
        "$ref") remote_tag=$object ;;
        "refs/tags/$previous") remote_base=$object ;;
        refs/tags/*)
            candidate=${name#refs/tags/}
            if [[ $candidate =~ $version ]] && newer "$candidate" "$tag"; then
                die "A newer release tag $candidate exists on origin."
            fi ;;
    esac
done <<< "$remote"
[[ $main == "$sha" ]] || die "Remote main changed. Update main and retry."
[[ $remote_base == "$(git rev-parse "refs/tags/$previous")" ]] || die "Previous tag $previous differs or is missing on origin."

if [[ -n $remote_tag ]]; then
    [[ $remote_tag == "$(git rev-parse --verify "$ref")" ]] || die "Conflicting tag $tag on origin."
    if [[ -n $release ]]; then
        echo "$release"
        exit 0
    fi
else
    [[ -z $release ]] || die "Release $tag already exists without its tag. Check $release"
    if ! git show-ref --verify --quiet "$ref"; then
        git tag -a "$tag" -m "$tag" "$sha"
    fi
    git push --no-follow-tags origin "$ref:$ref" || die "$tag exists locally. Check the push error and rerun $0 $tag."
fi

gh release create "$tag" --repo "$repo" --verify-tag --title "$tag" --notes-file - <<< "$notes" ||
    die "$tag is on GitHub and visible to Copier. Check the release error and rerun $0 $tag."
