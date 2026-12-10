# SPDX-License-Identifier: GPL-3.0-or-later
"""QGIS adapter; reusable independently of the plugin menu."""
import re
from qgis.core import (QgsVectorLayer,QgsField,QgsFeature,QgsGeometry,QgsPointXY,QgsCoordinateReferenceSystem,QgsUnitTypes,QgsWkbTypes)
from qgis.PyQt.QtCore import QMetaType
from qgis.core import Qgis
if Qgis.QGIS_VERSION_INT < 33800:
    from qgis.PyQt.QtCore import QVariant
    FIELD_DOUBLE, FIELD_INT, FIELD_STRING = QVariant.Type.Double, QVariant.Type.Int, QVariant.Type.String
else:
    FIELD_DOUBLE, FIELD_INT, FIELD_STRING = QMetaType.Type.Double, QMetaType.Type.Int, QMetaType.Type.QString
from .exchange import COLS,COORDS,need,rows,csv_text,read_geometry,read_section
def metric_crs(text):
    if text.strip().lower()=="local":return QgsCoordinateReferenceSystem()
    c=QgsCoordinateReferenceSystem(text.strip())
    need(c.isValid() and not c.isGeographic() and c.mapUnits()==QgsUnitTypes.DistanceMeters,"Choose an actual projected metre CRS or local")
    return c
def new_layer(kind,name,crs,fields):
    layer=QgsVectorLayer(kind,name,"memory");need(layer.isValid(),"Cannot create memory layer")
    layer.setCrs(crs);p=layer.dataProvider();p.addAttributes([QgsField(k,t) for k,t in fields]);layer.updateFields()
    layer.setCustomProperty("groundsurf/coordinate_reference",crs.authid() if crs.isValid() else "local / unreferenced metres")
    return layer
def geometry_layer(path,crs_text):
    records=read_geometry(path);crs=metric_crs(crs_text)
    fields=[(k,FIELD_DOUBLE if k in COORDS else FIELD_INT if k in ("trace_index","field_record","channel") else FIELD_STRING) for k in COLS]
    layer=new_layer("LineString","GroundSurf trace geometry (draft)",crs,fields)
    ff=[]
    for r in records:
        f=QgsFeature(layer.fields());f.setAttributes([r[k] for k in COLS])
        if all(r[k] is not None for k in COORDS[:4]):
            f.setGeometry(QgsGeometry.fromPolylineXY([QgsPointXY(r["sx"],r["sy"]),QgsPointXY(r["gx"],r["gy"])]))
        ff.append(f)
    need(layer.dataProvider().addFeatures(ff)[0],"Cannot create geometry layer")
    layer.updateExtents();layer.setCustomProperty("groundsurf/schema","geometry-v1");return layer
def export_geometry(layer,path):
    need(layer.customProperty("groundsurf/schema")=="geometry-v1","Select an imported GroundSurf geometry layer")
    # CRS assignment must not silently change the original coordinate frame.
    expected=layer.customProperty("groundsurf/coordinate_reference")
    need(expected==(layer.crs().authid() if layer.crs().isValid() else "local / unreferenced metres"),"Layer CRS changed; explicitly re-establish geometry before export")
    from qgis.core import NULL
    records=[]
    for f in layer.getFeatures():
        row={k:(None if f[k]==NULL else f[k]) for k in COLS}
        if f.hasGeometry():
            need(f.geometry().wkbType()==QgsWkbTypes.LineString,"Expected two-point line")
            pts=f.geometry().asPolyline();need(len(pts)==2,"Each trace line must have exactly two endpoints")
            old=[row[k] for k in COORDS[:4]];new=[pts[0].x(),pts[0].y(),pts[1].x(),pts[1].y()]
            if old!=new:
                for k,v in zip(COORDS,new):row[k]=v
                row["source"]=str(row["source"] or "")+"; edited in QGIS (draft)"
        elif row["role"]=="live":raise ValueError("Missing live trace geometry")
        records.append(row)
    text=csv_text(records);rows(text)
    with open(path,"x",encoding="utf-8",newline="") as stream:stream.write(text)
def section_layer(path,crs_text):
    m=read_section(path);crs=metric_crs(crs_text)
    if crs.isValid():
        # Require explicit matching reviewed CRS, not an arbitrary assignment.
        need(re.search(r"(?<![A-Za-z0-9])"+re.escape(crs.authid())+r"(?![A-Za-z0-9])",m["coordinate_system_as_reviewed"],re.I) is not None,"Chosen CRS must match the reviewed section CRS identifier")
    layer=new_layer("Point","GroundSurf "+m["kind"]+" CMP navigation (TWT)",crs,[(k,t) for k,t in [("cmp",FIELD_INT),("trace",FIELD_INT),("chainage_m",FIELD_DOUBLE),("dt_us",FIELD_INT),("samples",FIELD_INT),("domain",FIELD_STRING),("segy_sha256",FIELD_STRING)]])
    fs=[]
    for r in m["coordinates"]:
        f=QgsFeature(layer.fields());f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(r["x_m"],r["y_m"])))
        f.setAttributes([r["cmp"],r["trace"],r["nominal_chainage_m"],m["sample_interval_us"],m["samples"],"two-way time",m["studio_segy_sha256"]]);fs.append(f)
    need(layer.dataProvider().addFeatures(fs)[0],"Cannot create section navigation")
    layer.updateExtents();layer.setCustomProperty("groundsurf/schema","section-navigation-v1")
    layer.setCustomProperty("groundsurf/section_archive",str(path))
    layer.setCustomProperty("groundsurf/reviewed_crs",m["coordinate_system_as_reviewed"])
    return layer
