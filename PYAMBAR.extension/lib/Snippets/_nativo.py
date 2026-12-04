# -*- coding: utf-8 -*-
"""Carrega o C# da extensao (PYAMBAR.Nativo.dll) — chamado pelo startup.py.

Por que existe (14/10/2026): partes da aba precisam de C# (o painel Snap MEP
e um DockablePane), mas o botao continua na aba do pyRevit e a DLL viaja com
a extensao, pelo mesmo atualizador. Sem .addin.

Tres cuidados:

1. A DLL carregada fica TRAVADA ate o Revit fechar. Carregar direto de
   `<extensao>/nativo/` faria o atualizador (hooks/doc-opened.py) falhar no
   meio da copia. Por isso carrega uma COPIA em
   %APPDATA%/pyRevit/PYAMBAR/Nativo/<hash>/ — o arquivo da extensao fica livre.
2. O assembly nao descarrega: Reload do pyRevit roda o startup.py de novo.
   Ja carregado -> so pergunta ao Entrada.Registrar, que sabe nao repetir.
3. Lab e distribuicao na mesma maquina: a primeira extensao que carregar
   registra o painel; a segunda encontra o assembly e nao faz nada.
   Versao nova do C# so vale depois de reiniciar o Revit.
"""
import os
import shutil

import clr
clr.AddReference('System')
# no .NET 8 o SHA256 mora num assembly proprio: sem a referencia o IronPython
# da "Cannot import name SHA256" (medido 14/10/2026, Revit 2026 + pyRevit 7)
clr.AddReference('System.Security.Cryptography')
from System import AppDomain, BitConverter
from System.IO import File
from System.Reflection import Assembly
from System.Security.Cryptography import SHA256

NOME = 'PYAMBAR.Nativo'
PASTA_COPIAS = os.path.join(os.getenv('APPDATA', ''), 'pyRevit', 'PYAMBAR',
                            'Nativo')


def _ja_carregado():
    for asm in AppDomain.CurrentDomain.GetAssemblies():
        try:
            if asm.GetName().Name == NOME:
                return asm
        except Exception:
            continue
    return None


def _assinatura(caminho):
    dados = File.ReadAllBytes(caminho)
    return BitConverter.ToString(SHA256.HashData(dados)).replace('-', '')[:16]


def _copia_local(original):
    """Copia a DLL para APPDATA (uma pasta por conteudo) e limpa as antigas."""
    assinatura = _assinatura(original)
    pasta = os.path.join(PASTA_COPIAS, assinatura)
    destino = os.path.join(pasta, NOME + '.dll')
    if not os.path.isfile(destino):
        if not os.path.isdir(pasta):
            os.makedirs(pasta)
        temporario = destino + '.tmp'
        shutil.copyfile(original, temporario)
        try:
            os.rename(temporario, destino)
        except OSError:
            # outra sessao do Revit copiou o mesmo conteudo ao mesmo tempo
            if not os.path.isfile(destino):
                raise
            os.remove(temporario)
    for nome in os.listdir(PASTA_COPIAS):
        if nome == assinatura:
            continue
        # a copia de outra sessao do Revit aberta continua travada: fica
        # para a proxima vez
        shutil.rmtree(os.path.join(PASTA_COPIAS, nome), ignore_errors=True)
    return destino


def carregar(uiapp, extensao, aba):
    """Carrega a DLL da extensao e registra o painel. Devolve uma linha de log."""
    original = os.path.join(extensao, 'nativo', NOME + '.dll')
    asm = _ja_carregado()
    origem = u'ja carregado'
    if asm is None:
        if not os.path.isfile(original):
            return u'{}: sem nativo/{}.dll — nada a carregar'.format(aba, NOME)
        copia = _copia_local(original)
        asm = Assembly.LoadFrom(copia)
        origem = copia
    clr.AddReference(asm)
    from PYAMBAR.Nativo import Entrada
    return u'{}: {} ({})'.format(aba, Entrada.Registrar(uiapp, aba), origem)
