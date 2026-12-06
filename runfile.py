"""Runfile de exemplo do núcleo.

O overlay local (`runfile.local.py`) é carregado pelo loader, não por este
arquivo; use-o para caminhos e tarefas da sua máquina.
"""

from automate.run import series, task


@task
def hello():
    """Task de exemplo."""
    print("hello from Auto-Mate")
    return True


@task
def sync_clock():
    """Sincroniza o relógio do sistema (exemplo)."""
    print("sync_clock: configure no runfile.local.py")
    return True


@task
def update_apps():
    """Atualiza aplicativos (exemplo)."""
    print("update_apps: configure no runfile.local.py")
    return True


@task
def clean_temp():
    """Limpa temporários (exemplo)."""
    print("clean_temp: configure no runfile.local.py")
    return True


@task
def maintenance():
    """Manutenção de exemplo."""
    return series("sync_clock", "update_apps", "clean_temp")


@task
def default():
    """Task padrão (executada com /dev run)."""
    return maintenance()
