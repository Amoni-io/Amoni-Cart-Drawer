#!/usr/bin/env python3
"""Re-vendor third-party skills into .claude/skills at pinned commits.

Usage: python3 .claude/scripts/vendor-skills.py
To update a source, review its upstream diff, change its SHA below, and rerun.
Only folders listed in .claude/third-party/manifest.json are replaced, so
skills you write yourself in .claude/skills are left alone.
"""
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

CLAUDE = Path(__file__).resolve().parents[1]
SKILLS, META, SETTINGS = CLAUDE / "skills", CLAUDE / "third-party", CLAUDE / "settings.json"

# repo, commit, glob for skill folders, visibility (None = Claude sees name and description)
SOURCES = [
    ("emilkowalski/skills", "82d613b20ae1ef6e8c1951232d8f8edabf784f95", "skills/*", None),
    ("ConardLi/garden-skills", "bd5d426380cf7cded41104f271a819be55c6068b", "skills/*", None),
    ("elayadesign/ai-design-skills", "456d9e0d3e2d84c748bb143c6ca3d90c45e16213", "skills/*", None),
    ("jakubkrehel/skills", "2c72762dbc0c87b787ee4ec3e8c9de2579e57c5a", "skills/*", None),
    ("codeswithroh/tastemaker", "e94338dcfcbec66e27e3db913fd52264bfada882", "skills/*", None),
    ("Owl-Listener/designer-skills", "42241ae6e1f74a536a731923b4ea3ec24a3a6a43", "*/skills/*", "name-only"),
    ("MengTo/Skills", "e822e1e038c94172ed35ecf986c81249795bb7a8", "agent-skills/*/*", "user-invocable-only"),
]
MENGTO = "MengTo/Skills"
# Same folder name in two sources.
RENAME = {("Owl-Listener/designer-skills", "state-machine"): "ux-state-machine"}
# These push, publish, post or deploy. They run only when someone types /name.
MANUAL = {
    "build-daily-inspiration-sites",
    "publish-project-to-github", "x-bookmark-quote-posts", "write-like-meng-on-x", "ship-web-games",
    "short-release", "tiktok-post", "release-threeui-demo", "workflow-ship-change",
    "workflow-threads-manager", "workflow-score-to-target", "create-project-history",
    "workflow-progress-screenshots",
}
MEDIA = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".mp4", ".mp3", ".webm", ".glb", ".woff2"}


def skip(repo, rel, size):
    if "__pycache__" in rel.parts or rel.suffix == ".pyc" or rel.parts[0] == "evals":
        return True
    if repo != MENGTO:
        return False
    if rel.parts[0] == "demo":
        return rel.suffix in MEDIA or size > 200_000
    return rel.suffix == ".mp4" or rel.stem == "preview" and rel.suffix in MEDIA


def description(skill_md):
    front = skill_md.read_text().split("---", 2)[1]
    text = re.search(r"^description:\s*(.*(?:\n[ \t]+.*)*)", front, re.M).group(1)
    return " ".join(re.sub(r"^[>|][-+]?\s*\n", "", text).split()).strip("\"'")


def main():
    manifest_path = META / "manifest.json"
    old = json.loads(manifest_path.read_text())["skills"] if manifest_path.exists() else {}
    for name in old:
        shutil.rmtree(SKILLS / name, ignore_errors=True)
    shutil.rmtree(META, ignore_errors=True)
    META.mkdir(parents=True)

    skills, overrides, catalogue = {}, {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        for repo, sha, pattern, visibility in SOURCES:
            src = Path(tmp) / repo.replace("/", "-")
            git = ["git", "-C", str(src)]
            subprocess.run(["git", "init", "-q", str(src)], check=True)
            subprocess.run([*git, "fetch", "-q", "--depth", "1", f"https://github.com/{repo}", sha], check=True)
            subprocess.run([*git, "checkout", "-q", "FETCH_HEAD"], check=True)
            shutil.copy(src / "LICENSE", META / f"LICENSE-{repo.replace('/', '-')}")
            for folder in sorted(p.parent for p in src.glob(f"{pattern}/SKILL.md")):
                name = RENAME.get((repo, folder.name), folder.name)
                dest = SKILLS / name
                if dest.exists():
                    raise SystemExit(f"{name} from {repo} already exists; add it to RENAME")
                for f in sorted(folder.rglob("*")):
                    rel = f.relative_to(folder)
                    if f.is_file() and not f.is_symlink() and not skip(repo, rel, f.stat().st_size):
                        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy(f, dest / rel)
                if name != folder.name:
                    md = dest / "SKILL.md"
                    md.write_text(md.read_text().replace(f"name: {folder.name}", f"name: {name}", 1))
                upstream = folder.relative_to(src)
                skills[name] = {"repo": repo, "commit": sha, "path": str(upstream)}
                if visibility:
                    overrides[name] = visibility
                if repo == MENGTO and name not in MANUAL:
                    catalogue.setdefault(upstream.parts[1], []).append((name, description(dest / "SKILL.md")))

    write_index(catalogue)
    skills["mengto-index"] = {"generated": True}
    manifest_path.write_text(json.dumps({"skills": skills}, indent=1) + "\n")

    settings = json.loads(SETTINGS.read_text()) if SETTINGS.exists() else {}
    kept = {k: v for k, v in settings.get("skillOverrides", {}).items() if k not in old}
    settings["skillOverrides"] = {**kept, **overrides}
    SETTINGS.write_text(json.dumps(settings, indent=2) + "\n")
    print(f"{len(skills)} skills installed")


def write_index(catalogue):
    sha = next(s[1] for s in SOURCES if s[0] == MENGTO)
    out = [
        "---", "name: mengto-index",
        "description: Catalogue of Meng To's skills for web effects, landing-page styles, GSAP and scroll motion, "
        "three.js/WebGL, shaders, illustration, games and video. Use when a task needs one of these and no other "
        "listed skill fits.", "---", "", "# Meng To skill catalogue", "",
        "These skills are not in the skill list, to save context. Find the best match below, then read",
        "`.claude/skills/<name>/SKILL.md` and follow it. Load one or two, not a whole category.", "",
        "Demo media is not vendored. If a skill points to a missing `demo/` or preview file, it is at",
        f"https://github.com/{MENGTO}/tree/{sha}/agent-skills/<category>/<name>.", "",
        "Skills that push, publish, post or deploy are left out of this list on purpose. Do not read or follow",
        "them unless the user types their `/name`: " + ", ".join(f"`{m}`" for m in sorted(MANUAL)) + ".", "",
    ]
    for category, entries in sorted(catalogue.items()):
        out += [f"## {category}", ""]
        for name, desc in entries:
            out.append(f"- `{name}`: {desc if len(desc) <= 160 else desc[:157].rsplit(' ', 1)[0] + '…'}")
        out.append("")
    (SKILLS / "mengto-index").mkdir(parents=True)
    (SKILLS / "mengto-index" / "SKILL.md").write_text("\n".join(out))


main()
