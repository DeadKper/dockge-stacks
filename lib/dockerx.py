"""Docker compose helpers shared by stacks.py and per-stack bootstrap.py."""


def compose(run, d, *args, check=True):
    r = run(["docker", "compose", "--project-directory", str(d), *args])
    if check and r.returncode:
        raise RuntimeError(f"docker compose {' '.join(args)} failed in {d.name}")
    return r


def docker_exec(run, container, cmd, env=None, shell=False, capture=True):
    """docker exec with env vars passed as container env (-e). Shell=False runs
    argv directly; shell=True runs one sh -c string (args expand INSIDE the
    container — host-side $VAR expansion of exec argv is the empty-arg trap)."""
    argv = ["docker", "exec"]
    argv += [f"-e={k}={v}" for k, v in (env or {}).items()]
    argv += [container]
    if shell:
        argv += ["sh", "-c", cmd[0] if isinstance(cmd, list) else cmd]
    else:
        argv += cmd if isinstance(cmd, list) else [cmd]
    kw = {"capture_output": True, "text": True} if capture else {}
    return run(argv, **kw)
