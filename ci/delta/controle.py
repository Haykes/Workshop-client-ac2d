"""Atelier Delta 0.4. Exécution sur runner Ubuntu GitHub à usage unique."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import tarfile
import tempfile
import urllib.request
from xml.etree import ElementTree as ET

TOOLS = {
    "gitleaks": [
        "https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_x64.tar.gz",
        "551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb"
    ],
    "actionlint": [
        "https://github.com/rhysd/actionlint/releases/download/v1.7.12/actionlint_1.7.12_linux_amd64.tar.gz",
        "8aca8db96f1b94770f1b0d72b6dddcb1ebb8123cb3712530b08cc387b349a3d8"
    ],
    "hadolint": [
        "https://github.com/hadolint/hadolint/releases/download/v2.17.0/hadolint-linux-x86_64",
        "f6b18723466c74b16396a3d9a7018a7822592978a7246ddb6f4e2de1357706b3"
    ],
    "osv-scanner": [
        "https://github.com/google/osv-scanner/releases/download/v2.8.1/osv-scanner_linux_amd64",
        "57f5f728d1d2e5fe74c38e9e900d3ce707316b206360cfc3a798eb997d183b1f"
    ]
}
ROOT = Path.cwd()
BAD = {"Échec", "Indisponible", "Infrastructure"}
rows = []
temp = None
files = []
baseline = set()
changes = set()
tools = {}
env = {k:v for k,v in os.environ.items() if not k.startswith(("GITHUB_", "ACTIONS_", "RUNNER_"))}
env.update(CI="true", APP_ENV="test", APP_DEBUG="1", APP_SECRET="ephemeral-test-only",
           DATABASE_URL="sqlite:///:memory:", KERNEL_CLASS="App\\Kernel",
           MAILER_DSN="null://null", MESSENGER_TRANSPORT_DSN="in-memory://",
           NEXT_TELEMETRY_DISABLED="1", FLUTTER_SUPPRESS_ANALYTICS="true",
           npm_config_audit="false", npm_config_fund="false", GOMAXPROCS="2")


def safe_path(raw):
    path = str(raw).removeprefix(str(ROOT)+"/")
    if len(path)>180 or not re.fullmatch(r"[\w .()/@+-]+",path) or ".." in Path(path).parts:
        return ""
    return path


def record(tool, status, message, path="", line=1):
    # Aucun extrait du code ni de stdout/stderr. Seulement détails contrôlés.
    path=safe_path(path)
    line=int(line or 1)
    where=f"{path} L{line}" if path else "—"
    rows.append((tool,status,where,message))
    if status in BAD or status=="Avertissement":
        kind="error" if status in BAD else "warning"
        loc=f" file={path},line={line}," if path else " "
        print(f"::{kind}{loc}title={tool}::{message}")
    else:
        print(tool,"·",status,"·",message)
    return status not in BAD


def run(cmd,cwd=None,timeout=180):
    # Les sorties applicatives ne deviennent jamais des commandes du runner.
    return sp.run(cmd,cwd=cwd or ROOT,env=env,stdin=sp.DEVNULL,stdout=sp.PIPE,
                  stderr=sp.PIPE,timeout=timeout,text=True,errors="replace")


def phase(name,fn,*args):
    print("::group::"+name,flush=True)
    try:
        return fn(*args)
    except FileNotFoundError:
        return record(name,"Indisponible","Exécutable ou fichier requis absent. Vérifier la version et le chemin.")
    except sp.TimeoutExpired:
        return record(name,"Infrastructure","Délai dépassé. Vérifier le temps du contrôle et ses dépendances.")
    except Exception as exc:
        return record(name,"Infrastructure","Contrôle incomplet ("+type(exc).__name__+"). Vérifier la configuration et le format du rapport.")
    finally:
        print("::endgroup::",flush=True)


def binary(name):
    if name in tools:
        return tools[name]
    url,digest=TOOLS[name]
    dest=temp/name
    archive=temp/(name+".download")
    with urllib.request.urlopen(url,timeout=45) as r, archive.open("xb") as f:
        shutil.copyfileobj(r,f)
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=digest:
        raise ValueError("SHA-256")
    if url.endswith(".tar.gz"):
        with tarfile.open(archive) as t, dest.open("xb") as f:
            shutil.copyfileobj(t.extractfile(name),f)
    else:
        archive.rename(dest)
    dest.chmod(0o700)
    tools[name]=str(dest)
    return str(dest)


def git(*args):
    result=run(["git",*args])
    if result.returncode:
        raise RuntimeError("git")
    return result.stdout


def previous(cfg):
    global files, baseline, changes
    files=[Path(s) for s in git("ls-files","-z").split("\0") if s]
    if not files:
        raise ValueError("dépôt vide")
    for p in files:
        if p.is_symlink() or not p.resolve().is_relative_to(ROOT):
            raise ValueError("lien")
    sha=cfg["base"]
    if not re.fullmatch("[0-9a-f]{40}",sha):
        raise ValueError("SHA")
    baseline=set(git("ls-tree","-r","--name-only","-z",sha).split("\0"))
    changes=set(git("diff","--name-only","-z",sha,"HEAD").split("\0"))
    return record("Référence","OK",f"{len(files)} fichiers suivis, {len(changes)-int('' in changes)} modifiés depuis {sha[:12]}.")


def leaks(folder=None):
    scan="Gitleaks" if folder is None else "Gitleaks build"
    report=temp/"leaks.json"
    cfg=temp/"gitleaks.toml"
    cfg.write_text("[extend]\nuseDefault = true\n")
    cmd=[binary("gitleaks"),"git" if folder is None else "dir","--config",str(cfg),
         "--ignore-gitleaks-allow","--gitleaks-ignore-path",str(temp),"--no-banner",
         "--redact=100","--report-path",str(report),"--report-format","json","--exit-code=42"]
    scope="contenu généré"
    if folder is None:
        before=os.getenv("DELTA_BASE","")
        valid=re.fullmatch("[0-9a-f]{40}",before) and before!="0"*40
        if valid and not run(["git","merge-base","--is-ancestor",before,"HEAD"]).returncode:
            scope="nouveaux commits"
            opts=before+"..HEAD"
        else:
            scope="historique Git accessible"
            opts="--all"
        # Première installation et exécution manuelle couvrent tout l'historique.
        if not valid or run(["git","cat-file","-e",before+":ci/delta/controle.py"]).returncode:
            scope,opts="historique Git accessible","--all"
        cmd.append("--log-opts="+opts)
    result=run(cmd+[str(folder or ROOT)],timeout=360)
    if result.returncode not in (0,42) or re.search(r"\b(ERR|FTL|fatal)\b",result.stderr):
        raise RuntimeError("gitleaks")
    items=json.loads(report.read_text())
    report.unlink()
    if not isinstance(items,list) or bool(items)!=(result.returncode==42):
        raise ValueError("rapport")
    for item in items[:50]:
        rule=item["RuleID"]
        if not re.fullmatch("[a-z0-9-]{1,60}",rule):
            rule="secret"
        record(scan,"Échec",f"Critique · {rule}. Révoquer et remplacer si réel, retirer la valeur des sources.",item["File"],item["StartLine"])
    if items:
        return record(scan,"Échec",f"{len(items)} détection(s) · {scope}. Valeurs masquées.")
    return record(scan,"OK","Aucun signal · "+scope+".")


def security():
    initial=len(rows)
    for p in files:
        raw=str(p)
        first="historique" if raw in baseline and raw not in changes else "nouveau ou modifié"
        risk=bool(re.fullmatch(r"\.env(?:\..*)?\.local(?:\.php)?|\.env\.production|id_(rsa|ed25519)|.*\.(pfx|p12|key)",p.name))
        backup=p.suffix.lower() in (".bak",".old",".sql",".backup")
        public=any(s in ("public","www","dist","build","web") for s in p.parts[:-1])
        if risk or (public and (backup or p.name.startswith(".env"))):
            record("Fichier sensible","Échec",f"Risque élevé ({first}). Sortir ce fichier du suivi ou de la racine publique.",p)
        elif backup:
            record("Sauvegarde","Avertissement",f"Fichier {first}. Vérifier les données et exclure les copies des distributions.",p)
        if p.name in (".env",".env.prod",".env.production") or p.suffix in (".js",".jsx",".tsx",".ts",".yml",".yaml",".ini"):
            if not p.is_file() or p.stat().st_size>1000000:continue
            for n,line in enumerate(p.read_text(errors="replace").splitlines(),1):
                if re.search(r"(?:VITE_|REACT_APP_|NEXT_PUBLIC_)\w*(PASSWORD|PRIVATE_KEY|SECRET|ACCESS_TOKEN)",line,re.I):
                    record("Frontend","Échec","Variable potentiellement confidentielle exportée au navigateur. Garder la valeur côté serveur.",p,n)
                if re.search(r"^\s*APP_DEBUG\s*[:=]\s*['\"]?(1|true)",line,re.I) and "prod" in raw:
                    record("Production","Échec","Désactiver le débogage en production.",p,n)
                if raw.startswith(".github/workflows/") and re.search(r"^\s*(permissions:\s*write-all|pull_request_target:)",line):
                    record("Permissions","Échec","Revoir les droits et isoler les contributions non fiables.",p,n)
        if p.name=="Dockerfile" and re.search(r"(?mi)^\s*(?:COPY|ADD)\s+(\./?|[*])\s",p.read_text(errors="replace")):
            ignore=p.parent/".dockerignore"
            if not ignore.is_file() or not all(pattern in ignore.read_text() for pattern in (".env",".git")):
                record("Image Docker","Avertissement","Copie globale. Exclure les fichiers locaux, .git et sauvegardes du contexte de construction.",p)
    for p in [f for f in files if f.name=="composer.json" and "vendor" not in f.parts]:
        if not (p.parent/"symfony.lock").exists():continue
        for key in (".env.local",".env.prod.local",".env.local.php"):
            if run(["git","check-ignore","-q","--no-index",str(p.parent/key)]).returncode:
                record("Git","Avertissement","Exclure les variantes locales de .env dans .gitignore.",p.parent/".gitignore")
                break
    if len(rows)==initial:
        record("Configuration","OK","Aucun signal parmi les règles locales.")


def osv(lock):
    # Les bases d'avis sont publiques. Aucun manifeste envoyé à OSV.
    proc=run([binary("osv-scanner"),"scan","source","--offline","--download-offline-databases",
              "--no-resolve","--format=json","--lockfile",str(ROOT/lock)],temp,360)
    if proc.returncode not in (0,1):
        raise RuntimeError("OSV")
    data=json.loads(proc.stdout)
    alerts={}
    for result in data["results"]:
        for pkg in result.get("packages",[]):
            for vuln in pkg.get("vulnerabilities",[]):
                key=vuln["id"]
                if not re.fullmatch(r"(?:GHSA|CVE|OSV|PYSEC|MAL|GO|RUSTSEC|GSD)-[a-zA-Z0-9-]+",key):
                    key="Avis OSV"
                severity=(vuln.get("database_specific") or {}).get("severity","").upper()
                alerts[key]=severity in {"CRITICAL","HIGH","IMPORTANT"} or key.startswith("MAL-")
            for group in pkg.get("groups",[]):
                if float(group.get("max_severity") or 0)>=7:
                    for key in group.get("ids",[]):
                        if key in alerts:alerts[key]=True
    if bool(alerts)!=(proc.returncode==1):
        raise ValueError("OSV")
    for key,high in sorted(alerts.items(), key=lambda pair:not pair[1])[:40]:
        level="élevée ou critique" if high else "à évaluer"
        record("OSV","Échec" if high else "Avertissement",f"{key} · gravité {level}. Examiner l’avis et mettre à niveau le verrou.",lock)
    if not alerts:
        record("OSV","OK","Aucun avis détecté dans le verrou.",lock)


def infra(cfg):
    acts=[str(p) for p in files if str(p).startswith(".github/workflows/") and p.suffix in (".yaml",".yml")]
    proc=run([binary("actionlint"),"-format","{{json .}}",*acts])
    if proc.returncode:
        issues=json.loads(proc.stdout)
        if not issues:raise RuntimeError("actionlint")
        for issue in issues[:30]:
            record("actionlint","Échec","Workflow invalide. Vérifier le contexte, la syntaxe ou la commande shell.",issue["filepath"],issue["line"])
    else:record("actionlint","OK",f"{len(acts)} workflow(s).")


def docker(p):
    if p.name=="Dockerfile":
        output=run([binary("hadolint"),"--format","json",str(p)])
        if output.returncode not in (0,1):raise RuntimeError("hadolint")
        entries=json.loads(output.stdout)
        if output.returncode and not entries:raise RuntimeError("hadolint")
        for x in entries[:30]:
            code=x['code'] if re.fullmatch(r"(DL|SC)\d+",x["code"]) else "Dockerfile"
            record("Hadolint","Échec" if x["level"]=="error" else "Avertissement",code+" · vérifier la directive et la version de l’image.",p,x["line"])
        if not entries:record("Hadolint","OK","Dockerfile contrôlé.",p)
    else:
        if ".override." in p.name:
            return record("Compose","Non applicable","Surcharge seule, contrôlée avec le fichier principal.",p)
        args=["docker","compose","-f",str(p)]
        override=p.with_name(p.stem+".override"+p.suffix)
        if override.exists():args+=["-f",str(override)]
        execute("Compose",args+["config","--quiet","--no-interpolate","--no-env-resolution"],ROOT,p,"Vérifier le schéma et les références entre services.")

def execute(name,cmd,cwd,path,fix,timeout=180):
    p=run(cmd,cwd,timeout)
    if p.returncode==0:
        return record(name,"OK","Commande terminée.",path)
    if p.returncode in (126,127) or p.returncode<0:
        return record(name,"Indisponible","Commande absente, interrompue ou non exécutable.",path)
    log=p.stdout+"\n"+p.stderr
    matches=re.findall(r"(?m)^[ \t]*([\w./@ -]+\.(?:tsx?|jsx?|php|twig|ya?ml))[( :](\d+)(?:,\d+\))?.*?\b(TS\d{4}|error)?",log)
    for f,n,_ in matches[:10]:
        target=cwd/f
        if target.is_file() and target.resolve().is_relative_to(ROOT):
            record(name,"Échec",fix,target,n)
    code=re.search(r"\bTS[0-9]{4}\b",log)
    if code:fix=code.group()+" · "+fix
    line=re.search(r"(?:on line |at line |line |\.js:)(\d+)",log)
    return record(name,"Échec",fix+f" (sortie {p.returncode}).",path,line[1] if line else 1)


def lint_files(ext,cmd,name,fix):
    selected=[p for p in files if p.suffix.lower() in ext and not set(p.parts)&{"vendor","node_modules","Library","dist","build","jquery-ui-1.13.0"} and not p.name.endswith(".min.js")]
    if not selected:
        return record(name,"Non applicable","Aucun fichier source correspondant.")
    failed=0
    for p in selected:
        r=run([*cmd,str(ROOT/p)],timeout=20)
        if r.returncode:
            line=re.search(r"(?:on line |line |\.js:)(\d+)",r.stdout+r.stderr)
            record(name,"Échec",fix,p,line[1] if line else 1)
            failed+=1
    if not failed:record(name,"OK",f"{len(selected)} fichier(s).")
    return failed==0


def quality():
    issues=0
    for p in files:
        if p.suffix not in (".php",".jsx",".tsx",".ts",".js",".dart") or p.name.endswith(".min.js") or set(p.parts)&{"vendor","node_modules","Library","dist","build"}:
            continue
        if not p.is_file() or p.stat().st_size>1000000:continue
        count=len(p.read_bytes().splitlines())
        if count>500:
            state="historique" if str(p) in baseline and str(p) not in changes else "nouveau ou modifié"
            record("Taille","Avertissement",f"{count} lignes ({state}). Examiner les responsabilités de ce fichier.",p)
            issues+=1
    if not issues:record("Taille","OK","Aucun fichier de plus de 500 lignes dans la sélection.")
    record("Couverture","Non exécuté","Aucune référence de couverture vérifiée sur cette révision.")


def unit(name,cmd,folder,source):
    report=temp/"junit.xml"
    if report.exists():report.unlink()
    r=run(cmd+[str(report)],folder,300)
    if not report.is_file():
        return record(name,"Infrastructure","Rapport JUnit absent. Vérifier la commande, le bootstrap et les dépendances.",source)
    doc=ET.parse(report).getroot()
    cases=list(doc.iter("testcase"))
    errors=[c for c in cases if c.find("failure") is not None or c.find("error") is not None]
    skipped=sum(c.find("skipped") is not None for c in cases)
    for case in errors[:20]:
        p=case.get("file") or str(source)
        record(name,"Échec","Assertion ou exception détectée. Vérifier les données du test et le résultat attendu.",p,case.get("line","1"))
    passed=len(cases)-len(errors)-skipped
    msg=f"{passed} réussi(s), {len(errors)} en échec, {skipped} ignoré(s)."
    if not cases or skipped==len(cases):
        return record(name,"Échec","Aucun test obligatoire exécuté.",source)
    if r.returncode and not errors:
        return record(name,"Échec",msg+" Le lanceur signale également un échec.",source)
    return record(name,"Échec" if errors else ("Avertissement" if skipped else "OK"),msg,source)


def static(name,cmd,directory):
    r=run(cmd,directory)
    if r.returncode not in (0,1):
        raise RuntimeError(name)
    data=json.loads(r.stdout)
    if name=="PHPStan":
        entries=[(k,v["line"],v.get("identifier","PHPStan")) for k,info in data["files"].items() for v in info["messages"]]
        if data.get("errors"):raise RuntimeError(name)
    else:
        entries=[(item["filePath"],m.get("line",1),m.get("ruleId") or "syntax") for item in data for m in item["messages"]]
    if r.returncode and not entries:raise RuntimeError(name)
    if not entries:return record(name,"OK","Aucun diagnostic.")
    for path,line,rule in entries[:50]:
        raw=Path(path)
        if not raw.is_absolute():raw=directory/raw
        rel=raw.resolve().relative_to(ROOT).as_posix()
        historic=rel in baseline and rel not in changes
        style=rule in ("semi","quotes","indent","comma-dangle","no-unused-vars","react/prop-types")
        rule=rule if re.fullmatch(r"[\w./@-]{1,70}",rule) else name
        reason="fichier inchangé" if historic else "fichier modifié ou nouveau"
        record(name,"Avertissement" if historic or style else "Échec",f"{rule} · {reason}. Corriger la règle signalée ou le type attendu.",rel,line)
    if len(entries)>50:
        record(name,"Échec",f"{len(entries)} diagnostics. Revue requise au-delà des 50 premières annotations.")


def php(p,d,action):
    manifest=d/"composer.json"
    if action=="composer":
        if not (d/"composer.lock").is_file():return record("Composer","Échec","Ajouter le verrou.",manifest)
        config=json.loads(manifest.read_text())
        plugins=config.get("config",{}).get("allow-plugins",{})
        if not isinstance(plugins,dict) or any("*" in k or "?" in k for k,v in plugins.items() if v):
            return record("Composer","Échec","Limiter explicitement les plugins autorisés.",manifest)
        phase("Composer validate",execute,"Composer validate",["composer","--no-plugins","--no-scripts","validate","--no-check-publish"],d,manifest,"Synchroniser composer.json et composer.lock.")
        if not phase("Composer install",execute,"Composer install",["composer","install","--no-scripts","--no-progress","--no-interaction","--prefer-dist"],d,d/"composer.lock","Vérifier verrou, versions PHP et extensions.",300):
            return record("Symfony et tests","Non exécuté","Installation Composer en échec.",manifest)
        phase("Plateforme PHP",execute,"Plateforme",["composer","--no-plugins","check-platform-reqs"],d,manifest,"Aligner les versions et extensions requises.")
    # Symfony Runtime peut attendre un .env même si toutes les variables sont exportées.
    dotenv=d/".env"
    if not dotenv.exists():
        with dotenv.open("x") as f:f.write("APP_ENV=test\n")
    if action=="symfony":
        console=["php","bin/console","--env=test","--no-ansi","--no-interaction"]
        for cmd,path in [("lint:yaml","config"),("lint:twig","templates"),("lint:container","")]:
            if path and not (d/path).is_dir():
                record(cmd,"Non applicable","Dossier absent.",manifest)
            else:
                phase(cmd,execute,cmd,console+[cmd]+([path] if path else []),d,d/(path or "config/services.yaml"),"Vérifier la syntaxe, les services et les variables de test.")
        if (d/"config/packages/doctrine.yaml").exists():
            phase("Doctrine",execute,"Doctrine",console+["doctrine:schema:validate","--skip-sync"],d,d/"config/packages/doctrine.yaml","Contrôler le mapping Doctrine en environnement test.")
    if action=="phpunit":
        if p["tests"] or any((d/"tests").rglob("*Test.php")):
            phase("PHPUnit",unit,"PHPUnit",["php","vendor/bin/phpunit","--fail-on-empty-test-suite","--log-junit"],d,d/"phpunit.xml.dist")
        else:record("PHPUnit","Non applicable","Aucune classe *Test.php détectée.",manifest)
    if action=="stan":
        phase("PHPStan",static,"PHPStan",["php","vendor/bin/phpstan","analyse","--configuration=phpstan.dist.neon","--no-progress","--error-format=json"],d)
    if action=="style":
        style=run(["php","vendor/bin/php-cs-fixer","fix","--dry-run","--using-cache=no","--config=.php-cs-fixer.dist.php"],d)
        record("PHP CS Fixer",{0:"OK",8:"Avertissement"}.get(style.returncode,"Infrastructure"),
               {0:"Style vérifié.",8:"Différences de style. Exécuter le formateur en local."}.get(style.returncode,"Vérifier la configuration et la version de PHP CS Fixer (sortie "+str(style.returncode)+")."),d/".php-cs-fixer.dist.php")
    return True


def playwright(d):
    tool="node_modules/.bin/playwright"
    if not execute("Chromium",[tool,"install","chromium"],d,d/"package-lock.json","Vérifier le téléchargement de Chromium.",240):return
    # Le pilote déclare ./e2e, ses scénarios sont réellement dans tests/e2e.
    config=d/"playwright.delta.cjs"
    with config.open("x") as f:
        f.write("module.exports={testDir:'./tests/e2e',workers:1,reporter:'json',use:{browserName:'chromium'},webServer:{command:'php -S 127.0.0.1:8075 -t public public/index.php',url:'http://127.0.0.1:8075',timeout:30000}}")
    r=run([tool,"test","--config",str(config.resolve())],d,300)
    stats=json.loads(r.stdout)["stats"]
    ok=stats["expected"]>0 and stats["unexpected"]==0 and not r.returncode
    record("Playwright","OK" if ok else "Échec",f"{stats['expected']} attendu(s), {stats['unexpected']} inattendu(s).",d/"tests/e2e")


def node(p,d,action):
    lock=d/"package-lock.json"
    if not lock.is_file():return record("npm","Échec","Ajouter le verrou npm.",d/"package.json")
    if action=="npm":
        if not phase("npm ci",execute,"npm ci",["npm","ci","--ignore-scripts","--no-audit","--no-fund"],d,lock,"Synchroniser le verrou npm et les versions Node.",300):
            return record("Node","Non exécuté","Installation en échec. Tests et build indisponibles.",lock)
    cli="node_modules/.bin/"
    if action=="eslint":
        phase("ESLint",static,"ESLint",[cli+"eslint","src" if (d/"src").exists() else ".","--format","json"]+([] if (d/"eslint.config.mjs").exists() else ["--ext",".js,.jsx"]),d)
    if action=="tsc":
        phase("TypeScript",execute,"TypeScript",[cli+"tsc","--noEmit","--pretty","false"],d,d/"tsconfig.json","Vérifier les types et la configuration TypeScript.")
    if action=="vitest":
        phase("Vitest",unit,"Vitest",[cli+"vitest","run","--reporter=junit","--outputFile"],d,d/"package.json")
    if action=="playwright":phase("Playwright",playwright,d)
    if action=="build":
        if phase("Build",execute,"Build",["npm","run","build"],d,d/"package.json","Reproduire npm run build avec Node 24 et le verrou courant.",420):
            outputs=[d/f for f in ("dist","build",".next") if (d/f).is_dir()]
            if not outputs:record("Build","Échec","Aucun dossier de sortie attendu.",d/"package.json")
            for folder in outputs:
                phase("Secrets du build",leaks,folder)
                for f in folder.rglob("*"):
                    if f.name.startswith(".env") or f.suffix in (".pem",".sql",".bak",".key"):
                        record("Build","Échec","Retirer le fichier privé de la distribution.",f)


def flutter(p,d):
    path=d/"pubspec.yaml"
    if not execute("Dart pub",["flutter","pub","get"],d,path,"Vérifier les contraintes du SDK."):return
    if not (d/"pubspec.lock").exists():raise RuntimeError("pubspec.lock")
    record("Verrou Dart","Avertissement","Verrou généré pendant la CI. Versionner le verrou pour une application reproductible.",path)
    phase("Avis Dart",osv,d/"pubspec.lock")
    phase("Dart",execute,"Dart",["flutter","analyze","--no-fatal-infos","--no-fatal-warnings"],d,path,"Corriger les erreurs Dart.")
    if any((d/"test").rglob("*_test.dart")):
        phase("Tests Flutter",execute,"Tests Flutter",["flutter","test"],d,path,"Vérifier les tests Flutter.")
    else:record("Tests Flutter","Non applicable","Aucun fichier *_test.dart.")
    phase("Flutter Web",execute,"Flutter Web",["flutter","build","web","--release"],d,path,"Vérifier le SDK et les dépendances web.",420)

def html_check():
    import html.parser
    targets=[p for p in files if p.suffix.lower()==".html" and not set(p.parts)&{"vendor","node_modules","Library"}]
    class Links(html.parser.HTMLParser):
        def handle_starttag(self,tag,attrs):
            if tag not in ("img","script","link"):return
            for key,val in attrs:
                if key not in ("src","href") or not val or re.search(r"^(/|#|[a-z]+:)|[{}%$]",val,re.I):continue
                target=(page.parent/val.split("#")[0].split("?")[0]).resolve()
                if target.is_relative_to(ROOT) and not target.exists():
                    record("HTML","Avertissement","Ressource relative absente. Vérifier le chemin ou la génération au build.",page,self.getpos()[0])
    before=len(rows)
    for page in targets:
        parser=Links()
        parser.feed(page.read_text(errors="replace"))
        parser.close()
    if len(rows)==before:record("HTML","OK",f"{len(targets)} page(s) · liens relatifs script, style et image.")


def summary():
    failed=any(r[1] in BAD for r in rows) or not rows
    result="ÉCHEC" if failed else ("AVERTISSEMENTS" if any(r[1]=="Avertissement" for r in rows) else "SUCCÈS")
    lines=["## Atelier Delta · "+result,""]
    if os.getenv("GITHUB_RUN_ID"):
        url="https://github.com/"+os.environ["GITHUB_REPOSITORY"]+"/actions/runs/"+os.environ["GITHUB_RUN_ID"]
        lines+=["[Exécution]("+url+") · révision analysée "+os.environ["GITHUB_SHA"],""]
    lines+=["| Contrôle | État | Emplacement | Diagnostic et action |","|---|---|---|---|"]
    for row in rows[:500]:lines.append("| "+" | ".join(row)+" |")
    if len(rows)>500:lines.append("Résultats supplémentaires dans les groupes de contrôle.")
    text="\n".join(lines)
    print(text)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a") as out:print(text,file=out)
    return int(failed)



def perform(key,cfg):
    if key=="inventaire":
        previous(cfg)
        if not cfg["projects"]:
            record("Dépendances","Non applicable","Aucun manifeste applicatif pris en charge.")
        if not any(p.get("tests") or p.get("e2e") for p in cfg["projects"]):
            record("Tests","Non applicable","Aucune suite identifiée lors de l’inventaire initial.")
        return
    if key=="secrets":return leaks()
    if key=="securite":return security()
    if key=="actions":return infra(cfg)
    if key=="qualite":return quality()
    if key=="docker":
        for path in cfg["docker"]:phase("Conteneurs",docker,Path(path))
        return
    if key=="php":return lint_files({".php",".phtml"},["php","-l"],"PHP","Vérifier la syntaxe PHP.")
    if key=="js":return lint_files({".js",".mjs",".cjs"},["node","--check"],"Node","Vérifier la syntaxe JavaScript.")
    if key=="shell":return lint_files({".sh"},["shellcheck","--severity=error"],"ShellCheck","Vérifier le script avec shellcheck.")
    if key=="html":return html_check()
    match=re.fullmatch("([a-z]+)([0-9]+)",key)
    action,index=match.groups()
    p=cfg["projects"][int(index)]
    d=Path(p["path"])
    if d.is_absolute() or ".." in d.parts or not d.resolve().is_relative_to(ROOT) or not d.is_dir():
        return record("Composant","Échec","Chemin déclaré absent ou invalide.")
    if action=="osv":
        return osv(d/("composer.lock" if p["kind"]=="php" else "package-lock.json"))
    if action not in ("composer","npm","flutter"):
        name=("composer" if p["kind"]=="php" else "npm")+index
        if not (state/(name+".json")).is_file() or any(r[1] in BAD for r in read_rows(name)):
            return record(action,"Non exécuté","Installation préalable absente ou en échec.",d)
    if p["kind"]=="php":return php(p,d,action)
    if p["kind"]=="node":return node(p,d,action)
    if p["kind"]=="flutter":return flutter(p,d)
    raise ValueError("profil")


def read_rows(key):
    path=state/(key+".json")
    if path.is_symlink() or path.stat().st_size>2000000:raise ValueError("rapport")
    data=json.loads(path.read_text())
    if not data or not all(isinstance(row,list) and len(row)==4 and all(isinstance(x,str) for x in row) for row in data):
        raise ValueError("résultat")
    return data


def main():
    global temp,state
    key=sys.argv[1]
    cfg=json.loads(Path("ci/delta.json").read_text())
    state=Path(os.environ["RUNNER_TEMP"])/"delta-resultats"
    state.mkdir(exist_ok=True,mode=0o700)
    if not cfg["stages"] or any(not re.fullmatch("[a-z0-9]+",s) for s in cfg["stages"]):raise ValueError("étapes")
    if key=="bilan":
        for stage in cfg["stages"]:
            try:rows.extend(read_rows(stage))
            except Exception:record(stage,"Infrastructure","Étape absente ou résultat inutilisable.")
        if os.getenv("DELTA_STATUS","success")!="success" and not any(r[1] in BAD for r in rows):
            record("Préparation","Infrastructure","Une étape GitHub a échoué avant le bilan.")
        return summary()
    if key not in cfg["stages"]:return 1
    with tempfile.TemporaryDirectory() as work:
        temp=Path(work)
        if key!="inventaire":
            if not phase("Révision",previous,cfg):return 1
            rows.clear()
        phase(key,perform,key,cfg)
        if not rows:record(key,"Infrastructure","Étape sans résultat exploitable.")
        with (state/(key+".json")).open("x") as out:json.dump(rows,out,ensure_ascii=False)
        return int(any(r[1] in BAD for r in rows))


if __name__=="__main__":
    sys.exit(main())
