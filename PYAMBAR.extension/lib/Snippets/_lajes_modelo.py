# -*- coding: utf-8 -*-
"""Lajes reais do modelo (Floor do projeto e de TODOS os vinculos carregados).

Uma copia so do "achador de laje" que existia em tres lugares ate 01/12/2026:
`slp_core.SlabFinder` (Slab Passes), `ifr_passes.Lajes` (LOG) e
`fix_core.LajesAcima` (DistribuirFixtures) — mesmo metodo, copiado e colado.

Metodo (medido 06/10/2026, ver memoria api-passes-concrete-sleeve):
bbox em coordenadas do documento dono -> faces de topo/fundo
(`HostObjectUtils.GetTopFaces/GetBottomFaces`) -> `Face.Project` do ponto.
A espessura do tipo e a altura da caixa NAO servem: engrossamento e laje
sobreposta mudam a espessura no ponto.

Independe de vista (diferente do ReferenceIntersector, que respeita caixa de
corte e visibilidade — memoria api-reference-intersector).

Vinculos: TODAS as instancias carregadas, cada uma com o seu
`GetTotalTransform`. O LOG pegava so a primeira instancia de cada arquivo.

O pyRevit guarda modulos em cache: nada de `doc` no import.
"""
import math

import clr
clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import (
    BuiltInParameter, Face, FilteredElementCollector, Floor, HostObjectUtils,
    RevitLinkInstance, XYZ
)

from Snippets._passes_laje import laje_no_ponto

#: pes — topo da laje "na cota do nivel" (= _passes_laje._TOPO)
TOL_TOPO = 0.1
#: pes — ate onde descer juntando lajes encostadas (engrossamento)
FUNDO_MAX = 4.0
#: pes — a projecao na face tem de cair sobre o proprio XY
_TOL_XY = 0.01


class LajesDoModelo(object):
    """Floors do projeto e dos vinculos, lidos uma vez no construtor."""

    def __init__(self, documento):
        self._pisos = []
        self._juntar(documento, None)
        for instancia in FilteredElementCollector(documento).OfClass(RevitLinkInstance):
            doc_vinculo = instancia.GetLinkDocument()
            if doc_vinculo is not None:
                self._juntar(doc_vinculo, instancia.GetTotalTransform())

    def _juntar(self, documento, transform):
        inversa = transform.Inverse if transform is not None else None
        for piso in FilteredElementCollector(documento).OfClass(Floor):
            caixa = piso.get_BoundingBox(None)
            if caixa is not None:
                self._pisos.append((piso, transform, inversa, caixa))

    @property
    def total(self):
        return len(self._pisos)

    @staticmethod
    def _z_na_face(piso, transform, refs, local):
        """Z (projeto) da primeira face de `refs` sob o ponto; None se nenhuma."""
        for ref in refs:
            face = piso.GetGeometryObjectFromReference(ref)
            if not isinstance(face, Face):
                continue
            projecao = face.Project(local)
            if projecao is None:
                continue
            p = projecao.XYZPoint
            if math.hypot(p.X - local.X, p.Y - local.Y) > _TOL_XY:
                continue
            return (transform.OfPoint(p) if transform is not None else p).Z
        return None

    def no_ponto(self, x, y, cota, tol_topo=TOL_TOPO, fundo_max=FUNDO_MAX):
        """(topo, fundo) em pes do projeto da laje na cota; None se nao ha.

        Junta TODAS as lajes sob o XY ate `fundo_max` abaixo da cota e deixa
        `laje_no_ponto` decidir: a mais funda entre as de topo na cota, mais
        as encostadas embaixo (engrossamento modelado como laje separada).
        """
        ponto = XYZ(x, y, cota)
        lajes = []
        for piso, transform, inversa, caixa in self._pisos:
            local = inversa.OfPoint(ponto) if inversa is not None else ponto
            if not (caixa.Min.X <= local.X <= caixa.Max.X and
                    caixa.Min.Y <= local.Y <= caixa.Max.Y):
                continue
            if caixa.Max.Z < local.Z - fundo_max or caixa.Min.Z > local.Z + tol_topo:
                continue            # laje de outro pavimento
            topo = self._z_na_face(piso, transform, HostObjectUtils.GetTopFaces(piso), local)
            if topo is None or not cota - fundo_max <= topo <= cota + tol_topo:
                continue
            fundo = self._z_na_face(piso, transform, HostObjectUtils.GetBottomFaces(piso), local)
            if fundo is None:
                espessura = piso.get_Parameter(BuiltInParameter.FLOOR_ATTR_THICKNESS_PARAM)
                fundo = topo - espessura.AsDouble() if espessura else None
            if fundo is not None:
                lajes.append((topo, fundo))
        return laje_no_ponto(lajes, cota, tol_topo)

    def fundo_acima(self, ponto):
        """Z (projeto) do fundo da primeira laje ACIMA do ponto; None se nao ha.

        Todas as faces de fundo sob o XY entram (laje com rebaixo tem mais de
        uma) — vale a mais baixa acima do ponto. Haste do Loop Hanger.
        """
        melhor = None
        for piso, transform, inversa, caixa in self._pisos:
            local = inversa.OfPoint(ponto) if inversa is not None else ponto
            if not (caixa.Min.X <= local.X <= caixa.Max.X and
                    caixa.Min.Y <= local.Y <= caixa.Max.Y):
                continue
            if caixa.Max.Z < local.Z:
                continue
            for ref in HostObjectUtils.GetBottomFaces(piso):
                face = piso.GetGeometryObjectFromReference(ref)
                if not isinstance(face, Face):
                    continue
                projecao = face.Project(local)
                if projecao is None:
                    continue
                p = projecao.XYZPoint
                if math.hypot(p.X - local.X, p.Y - local.Y) > _TOL_XY:
                    continue
                z = (transform.OfPoint(p) if transform is not None else p).Z
                if z > ponto.Z and (melhor is None or z < melhor):
                    melhor = z
        return melhor
