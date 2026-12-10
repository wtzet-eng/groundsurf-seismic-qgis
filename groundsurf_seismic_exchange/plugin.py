# SPDX-License-Identifier: GPL-3.0-or-later
from qgis.PyQt.QtWidgets import QFileDialog, QInputDialog, QMessageBox
try:
    from qgis.PyQt.QtGui import QAction
except ImportError:
    from qgis.PyQt.QtWidgets import QAction
from qgis.PyQt.QtGui import QDesktopServices, QIcon
from qgis.PyQt.QtCore import QUrl
from pathlib import Path
from qgis.core import QgsProject
from .layers import geometry_layer,export_geometry,section_layer
class Plugin:
    def __init__(self,iface):self.iface=iface;self.actions=[]
    def initGui(self):
        for name,fn in [("Import trace geometry CSV",self.import_geometry),("Export selected geometry layer",self.export),("Import section navigation ZIP",self.import_section),("Open GroundSurf Seismic",self.open_seismic)]:
            a=QAction(QIcon(str(Path(__file__).with_name("icon.png"))),name,self.iface.mainWindow());a.triggered.connect(fn);self.iface.addPluginToVectorMenu("GroundSurf Seismic Exchange",a);self.actions.append(a)
    def unload(self):
        for a in self.actions:self.iface.removePluginVectorMenu("GroundSurf Seismic Exchange",a);a.deleteLater()
        self.actions=[]
    def open_seismic(self):
        QDesktopServices.openUrl(QUrl("https://wtzet-eng.github.io/groundsurf-seismic-web/"))
    def crs(self):
        s,ok=QInputDialog.getText(self.iface.mainWindow(),"Reviewed coordinates","Enter actual projected metre CRS (EPSG:code), or local for unreferenced metres:")
        return s if ok and s.strip() else None
    def open(self,kind,fn):
        p,_=QFileDialog.getOpenFileName(self.iface.mainWindow(),"Open GroundSurf exchange","",kind)
        if not p:return
        crs=self.crs()
        if crs is None:return
        try:QgsProject.instance().addMapLayer(fn(p,crs))
        except Exception as e:QMessageBox.warning(self.iface.mainWindow(),"GroundSurf exchange",str(e))
    def import_geometry(self):self.open("Geometry (*.csv)",geometry_layer)
    def import_section(self):self.open("Section transfer (*.zip)",section_layer)
    def export(self):
        p,_=QFileDialog.getSaveFileName(self.iface.mainWindow(),"Export new draft CSV","","Geometry (*.csv)")
        if not p:return
        try:
            layer=self.iface.activeLayer()
            if layer is None:raise ValueError("Select an imported geometry layer")
            export_geometry(layer,p)
            QMessageBox.information(self.iface.mainWindow(),"GroundSurf exchange","Draft CSV saved. Reimport against original evidence and review geometry in Seismic. Existing files are never overwritten.")
        except Exception as e:QMessageBox.warning(self.iface.mainWindow(),"GroundSurf exchange",str(e))
