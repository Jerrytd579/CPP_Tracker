from __future__ import annotations
import bisect
import csv
from contextlib import ExitStack
from dataclasses import asdict
import json
import math
from pathlib import Path
import sys
import time
import cv2
import numpy as np
from PySide6.QtCore import Qt,QRectF,QPointF,QTimer,QThread,Signal,QSignalBlocker
from PySide6.QtGui import QColor,QImage,QPixmap,QPen,QBrush,QPainter,QShortcut,QKeySequence
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,
    QPushButton,QLabel,QComboBox,QCheckBox,QGroupBox,QFileDialog,QMessageBox,
    QGraphicsView,QGraphicsScene,QTableWidget,QTableWidgetItem,QHeaderView,
    QListWidget,QAbstractItemView,QSplitter,QProgressBar,QSlider,QInputDialog,QScrollArea,QTabWidget)
from .core import (Zone,TrackingSettings,Detector,Detection,Sample,validate_zones,zone_at,
                   visits_from_samples,timecode,parse_time,export_results)
from .video import probe,read_frame,VideoReader,analyze
from .capture import CameraWorker
from .calibration import measure_intensity,suggest_threshold,snap_rectangle
from .widgets import BrightnessScale, TimeField, ValueSlider
from .theme import ROOM_INKS, ROOM_PENS, VIDEO_MATTE, use_light_appearance
from . import __version__

ROOT=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parents[1]))

def read_reference(path, shape):
    try:
        image = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
    except (OSError, cv2.error) as error:
        raise ValueError('The empty-arena image could not be opened.') from error
    if image is None or (shape is not None and image.shape[:2] != shape):
        raise ValueError('Choose an empty-arena image with the same dimensions as the video.')
    return image

class VideoCanvas(QGraphicsView):
    rectangle_drawn=Signal(object)
    sample_drawn=Signal(object)
    selection_cancelled=Signal()
    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setObjectName('monitor')
        self.setBackgroundBrush(QColor(VIDEO_MATTE))
        self.setRenderHint(QPainter.Antialiasing)
        self.picture=self.scene().addPixmap(QPixmap())
        self.zones=[];self.overlays=[];self.guides=[]
        self.start=None;self.temp=None;self.drawing=False;self.draw_mode='zone'
        self.snap_enabled=True;self.snap_exclude=None;self.snap_screen_pixels=16
        self.setMinimumSize(480,290)
        self.setFrameShape(QGraphicsView.NoFrame)

    def set_frame(self,frame,zones,detection=None):
        rgb=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB)
        h,w=rgb.shape[:2]
        image=QImage(rgb.data,w,h,rgb.strides[0],QImage.Format_RGB888).copy()
        self.picture.setPixmap(QPixmap.fromImage(image))
        self.scene().setSceneRect(0,0,w,h)
        self.zones=zones
        for o in self.overlays:self.scene().removeItem(o)
        self.overlays=[]
        for i,z in enumerate(zones):
            color=QColor(ROOM_PENS[i % len(ROOM_PENS)])
            bounds = QRectF(z.x1, z.y1, z.x2 - z.x1, z.y2 - z.y1)
            halo = QPen(QColor(0, 0, 0, 160), 4)
            halo.setCosmetic(True)
            outline = self.scene().addRect(bounds, halo)
            pen = QPen(color, 2)
            pen.setCosmetic(True)
            fill = QColor(color)
            fill.setAlpha(15)
            region = self.scene().addRect(bounds, pen, QBrush(fill))
            label = self.scene().addSimpleText(z.name)
            label.setBrush(color)
            label.setPos(z.x1 + 7, z.y1 + 5)
            font = label.font()
            font.setPixelSize(max(14, int(w / 64)))
            font.setBold(True)
            label.setFont(font)
            plate = self.scene().addRect(label.sceneBoundingRect().adjusted(-3, -1, 3, 1),
                                        QPen(Qt.NoPen), QBrush(QColor(24, 28, 24, 222)))
            plate.setZValue(1)
            label.setZValue(2)
            self.overlays.extend([outline, region, plate, label])
        if detection and detection.center:
            x, y = detection.center
            for ink, width in [('#31202b', 4), ('#ff477a', 2)]:
                pen = QPen(QColor(ink), width)
                pen.setCosmetic(True)
                items = [self.scene().addLine(x-10, y, x+10, y, pen),
                         self.scene().addLine(x, y-10, x, y+10, pen),
                         self.scene().addEllipse(x-4, y-4, 8, 8, pen)]
                for item in items:
                    item.setZValue(3)
                self.overlays.extend(items)
        self.fitInView(self.sceneRect(),Qt.KeepAspectRatio)

    def snap_tolerance(self):
        return self.snap_screen_pixels/max(.0001,self.transform().m11())

    def begin_selection(self,mode='zone',exclude=None):
        self.cancel_drawing();self.draw_mode=mode;self.snap_exclude=exclude;self.drawing=True
        self.setCursor(Qt.CrossCursor);self.setFocus()

    def clear_guides(self):
        for item in self.guides:self.scene().removeItem(item)
        self.guides=[]

    def cancel_drawing(self):
        if self.temp is not None:self.scene().removeItem(self.temp)
        self.clear_guides()
        self.temp=None;self.start=None;self.drawing=False;self.snap_exclude=None;self.unsetCursor()

    def resizeEvent(self,event):
        super().resizeEvent(event);self.fitInView(self.sceneRect(),Qt.KeepAspectRatio)

    def bounded(self,p):
        rect=self.sceneRect()
        return QPointF(max(0,min(rect.width(),p.x())),max(0,min(rect.height(),p.y())))

    def selection_rect(self,p):
        rect=QRectF(self.start,p).normalized()
        coords=(rect.left(),rect.top(),rect.right(),rect.bottom())
        guides=[]
        if self.draw_mode=='zone' and self.snap_enabled:
            neighbors=[z for i,z in enumerate(self.zones) if i!=self.snap_exclude]
            coords,guides=snap_rectangle(coords,neighbors,self.snap_tolerance())
        return QRectF(QPointF(coords[0],coords[1]),QPointF(coords[2],coords[3])),guides

    def update_selection(self,p):
        rect,guides=self.selection_rect(p);self.temp.setRect(rect);self.clear_guides()
        pen=QPen(QColor('#73f3b5'),2,Qt.DashLine);pen.setCosmetic(True)
        for axis,value in guides:
            if axis=='x':line=self.scene().addLine(value,0,value,self.sceneRect().height(),pen)
            else:line=self.scene().addLine(0,value,self.sceneRect().width(),value,pen)
            line.setZValue(5);self.guides.append(line)

    def mousePressEvent(self,event):
        if self.drawing and event.button()==Qt.RightButton:
            self.cancel_drawing();self.selection_cancelled.emit();return
        if self.drawing and event.button()==Qt.LeftButton and not self.picture.pixmap().isNull():
            hit = self.mapToScene(event.position().toPoint())
            if not self.sceneRect().contains(hit):
                return
            self.start = self.bounded(hit)
            pen=QPen(QColor('#f4c475' if self.draw_mode=='sample' else '#ffffff'),2);pen.setCosmetic(True)
            self.temp=self.scene().addRect(QRectF(self.start,self.start),pen);self.temp.setZValue(10)
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self,event):
        if self.start is not None and self.temp is not None:
            self.update_selection(self.bounded(self.mapToScene(event.position().toPoint())));return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self,event):
        if self.start is not None and self.temp is not None and event.button()==Qt.LeftButton:
            self.update_selection(self.bounded(self.mapToScene(event.position().toPoint())))
            rect=self.temp.rect();mode=self.draw_mode;self.cancel_drawing()
            coords=(rect.left(),rect.top(),rect.right(),rect.bottom())
            if mode=='sample':self.sample_drawn.emit(coords)
            elif rect.width()>=5 and rect.height()>=5:self.rectangle_drawn.emit(coords)
            else:self.selection_cancelled.emit()
            return
        super().mouseReleaseEvent(event)

class AnalysisWorker(QThread):
    progress=Signal(float,object,object,float)
    result=Signal(object,object)
    error=Signal(str)
    def __init__(self,path,zones,settings,start,end,background):
        super().__init__()
        self.args=(path,zones,settings,start,end,background)
        self.cancelled=False
        self.last_emit=0
    def report(self,p,frame,d,t):
        now=time.monotonic()
        if now-self.last_emit>.1 or p>=1:
            self.progress.emit(p,frame,d,t);self.last_emit=now
    def run(self):
        try:
            samples,meta=analyze(*self.args,progress=self.report,cancel=lambda:self.cancelled)
            meta['tracking_settings']=asdict(self.args[2])
            self.result.emit(samples,meta)
        except Exception as e:
            self.error.emit(str(e))

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        use_light_appearance(QApplication.instance())
        self.setWindowTitle(f'CPP Tracker {__version__} • Conditioned place preference')
        self.resize(1440,960)
        self.path=None;self.info=None;self.frame=None;self.when=0;self.zones=[]
        self.samples=[];self.visits=[];self.sample_starts=[];self.metadata={}
        self.background=None;self.background_path=None
        self.ambiguity_ratio=.7;self.max_gap_s=.5
        self.rat_intensity=None;self.floor_intensity=None;self.sampling_target=None;self.sampling_frame=None
        self.zone_edit_index=None;self.zone_history=[];self.suggested_cutoff=None;self.last_sample_mode='light'
        self.worker=None;self.camera=None;self.recording=False;self.record_pending=False
        self.reader=None;self.iterator=None;self.next_frame=None
        self.play_start=0;self.play_end=0;self.playing=False
        self.player_timer=QTimer(self);self.player_timer.setInterval(10);self.player_timer.timeout.connect(self.play_tick)
        self.build_ui()
        self.escape=QShortcut(QKeySequence('Escape'),self);self.escape.activated.connect(self.cancel_selection)
        self.preview_timer=QTimer(self);self.preview_timer.setSingleShot(True);self.preview_timer.setInterval(35);self.preview_timer.timeout.connect(self.redraw)
        self.table.setAlternatingRowColors(True)
        self.refresh_enabled()

    def build_ui(self):
        central=QWidget();self.setCentralWidget(central)
        root=QVBoxLayout(central);root.setContentsMargins(20,16,20,16);root.setSpacing(12)
        bar=QHBoxLayout()
        title=QLabel('CPP TRACKER');title.setObjectName('brand')
        subtitle=QLabel('Room occupancy · single animal');subtitle.setObjectName('muted')
        bar.addWidget(title);bar.addWidget(subtitle);bar.addStretch()
        self.demo_button=QPushButton('Try demo');self.demo_button.clicked.connect(self.open_demo)
        self.open_button=QPushButton('Import video');self.open_button.setObjectName('primary');self.open_button.clicked.connect(self.open_video)
        self.session_button=QPushButton('Open results');self.session_button.clicked.connect(self.open_results)
        bar.addWidget(self.demo_button);bar.addWidget(self.open_button);bar.addWidget(self.session_button)
        root.addLayout(bar)
        split=QSplitter(Qt.Horizontal);root.addWidget(split,1)
        sidebar=QWidget();sidebar.setMinimumWidth(365);sidebar.setMaximumWidth(405)
        shell=QVBoxLayout(sidebar);shell.setContentsMargins(0,0,6,0);shell.setSpacing(8)
        split.addWidget(sidebar)
        source=QGroupBox('Video source');sl=QVBoxLayout(source)
        self.source_label=QLabel('Import a file or connect a camera.');self.source_label.setWordWrap(True);sl.addWidget(self.source_label)
        row=QHBoxLayout();self.camera_index=QComboBox()
        self.camera_index.addItems([f'Camera {index}' for index in range(21)])
        self.camera_button=QPushButton('Connect');self.camera_button.clicked.connect(self.toggle_camera)
        row.addWidget(self.camera_index);row.addWidget(self.camera_button);sl.addLayout(row);shell.addWidget(source)
        self.setup_tabs=QTabWidget();shell.addWidget(self.setup_tabs,1)
        actions=QVBoxLayout();actions.setSpacing(6);shell.addLayout(actions)
        rooms=QGroupBox('Room boundaries');rl=QVBoxLayout(rooms)
        self.room_list=QListWidget();self.room_list.setMaximumHeight(95);self.room_list.currentRowChanged.connect(self.refresh_enabled);rl.addWidget(self.room_list)
        self.draw_button=QPushButton('Draw room rectangle');self.draw_button.clicked.connect(self.begin_draw);rl.addWidget(self.draw_button)
        row=QHBoxLayout();self.rename_button=QPushButton('Rename');self.rename_button.clicked.connect(self.rename_zone)
        self.delete_button=QPushButton('Remove');self.delete_button.clicked.connect(self.delete_zone)
        row.addWidget(self.rename_button);row.addWidget(self.delete_button);rl.addLayout(row)
        self.snap_check=QCheckBox('Snap edges while drawing');self.snap_check.setChecked(True)
        self.snap_check.setToolTip('Edges within 16 display pixels align exactly. Green guides show the shared coordinates.')
        self.snap_check.toggled.connect(self.snap_toggled);rl.addWidget(self.snap_check)
        row=QHBoxLayout();self.redraw_zone_button=QPushButton('Redraw selected');self.redraw_zone_button.clicked.connect(self.begin_redraw)
        self.snap_zone_button=QPushButton('Snap selected edges');self.snap_zone_button.clicked.connect(self.snap_selected_zone)
        row.addWidget(self.redraw_zone_button);row.addWidget(self.snap_zone_button);rl.addLayout(row)
        self.undo_zone_button=QPushButton('Undo room change');self.undo_zone_button.clicked.connect(self.undo_zone_change);rl.addWidget(self.undo_zone_button)
        row=QHBoxLayout();self.load_config_button=QPushButton('Load setup');self.load_config_button.clicked.connect(self.load_setup)
        self.save_config_button=QPushButton('Save setup');self.save_config_button.clicked.connect(self.save_setup)
        row.addWidget(self.load_config_button);row.addWidget(self.save_config_button);rl.addLayout(row)
        tip=QLabel('Green guides show snapped edges. To close a gap, select a room and click Snap selected edges. Unassigned areas still count as Outside.');tip.setWordWrap(True);tip.setObjectName('muted');rl.addWidget(tip);self.add_setup_tab(rooms,'Rooms')
        track=QGroupBox('Body detection');tl=QVBoxLayout(track);tl.setSpacing(5)
        self.mode=QComboBox();self.mode.setMinimumContentsLength(13);self.mode.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.mode.addItem('Light rat / dark floor','light');self.mode.addItem('Dark rat / light floor','dark');self.mode.addItem('Empty-arena difference','background')
        tl.addWidget(self.mode)
        self.mask_check=QCheckBox('Show detection mask');self.mask_check.toggled.connect(self.redraw);tl.addWidget(self.mask_check)
        row=QHBoxLayout();self.sample_rat_button=QPushButton('Sample rat');self.sample_floor_button=QPushButton('Sample floor')
        self.sample_rat_button.clicked.connect(lambda:self.begin_sample('rat'));self.sample_floor_button.clicked.connect(lambda:self.begin_sample('floor'))
        row.addWidget(self.sample_rat_button);row.addWidget(self.sample_floor_button);tl.addLayout(row)
        self.sample_hint=QLabel('Drag a small patch inside the rat, then a patch of floor. Escape cancels.');self.sample_hint.setWordWrap(True);self.sample_hint.setObjectName('muted');tl.addWidget(self.sample_hint)
        self.rat_readout=QLabel('Rat: not sampled');self.floor_readout=QLabel('Floor: not sampled')
        for label in (self.rat_readout,self.floor_readout):label.setWordWrap(True);tl.addWidget(label)
        self.brightness_scale=BrightnessScale();tl.addWidget(self.brightness_scale)
        self.suggestion_label=QLabel('Sample both areas for a suggested cutoff.');self.suggestion_label.setWordWrap(True);self.suggestion_label.setObjectName('muted');tl.addWidget(self.suggestion_label)
        self.apply_cutoff_button=QPushButton('Use suggested cutoff');self.apply_cutoff_button.clicked.connect(self.apply_suggested_cutoff);tl.addWidget(self.apply_cutoff_button)
        self.threshold=ValueSlider(1,254,155)
        self.min_area=ValueSlider(1,10000000,250,logarithmic=True)
        self.max_area=ValueSlider(2,10000000,30000,logarithmic=True)
        self.opening=ValueSlider(1,51,7,odd=True)
        for name,widget in [('Threshold',self.threshold),('Minimum body area (px²)',self.min_area),('Maximum body area (px²)',self.max_area),('Tail / noise filter',self.opening)]:
            widget.slider.setAccessibleName(name)
            widget.editor.setAccessibleName(name+' exact value')
            tl.addWidget(QLabel(name));tl.addWidget(widget)
        self.bg_button=QPushButton('Load empty-arena image');self.bg_button.clicked.connect(self.load_background);tl.addWidget(self.bg_button)
        for widget in [self.threshold,self.min_area,self.max_area,self.opening]:widget.valueChanged.connect(self.tracking_changed)
        self.mode.currentIndexChanged.connect(self.tracking_changed)
        self.add_setup_tab(track,'Detection')
        timing=QGroupBox('Experiment timing');tf=QFormLayout(timing)
        self.start_time = TimeField('00:00')
        self.end_time = TimeField('20:00')
        self.start_input = self.start_time.editor
        self.end_input = self.end_time.editor
        self.start_time.slider.setAccessibleName('Video start')
        self.end_time.slider.setAccessibleName('Video end')
        self.start_time.upper_neighbor = self.end_input
        self.end_time.lower_neighbor = self.start_input
        self.live_time = TimeField('20:00', live_minutes=True)
        self.max_input = self.live_time.editor
        self.live_time.slider.setAccessibleName('Live duration in minutes')
        tf.addRow('Video start', self.start_time)
        tf.addRow('Video end', self.end_time)
        tf.addRow('Live duration', self.live_time)
        hint=QLabel('Drag to choose video times or type an exact time such as 20:00. The live slider moves in whole minutes. Recording stops at the chosen duration.');hint.setWordWrap(True);hint.setObjectName('muted');tf.addRow(hint);self.add_setup_tab(timing,'Timing')
        self.analyze_button=QPushButton('Analyze selected interval');self.analyze_button.setObjectName('primary');self.analyze_button.clicked.connect(self.run_analysis);actions.addWidget(self.analyze_button)
        self.record_button=QPushButton('Start live recording');self.record_button.clicked.connect(self.start_recording);actions.addWidget(self.record_button)
        self.stop_button=QPushButton('Stop');self.stop_button.clicked.connect(self.stop_work);actions.addWidget(self.stop_button)
        self.export_button=QPushButton('Export CSV + session');self.export_button.clicked.connect(self.export);actions.addWidget(self.export_button)
        right=QWidget();rlay=QVBoxLayout(right);rlay.setContentsMargins(4,0,0,0);rlay.setSpacing(10);split.addWidget(right);split.setStretchFactor(1,1)
        self.canvas=VideoCanvas();self.canvas.rectangle_drawn.connect(self.add_zone);self.canvas.sample_drawn.connect(self.finish_sample);self.canvas.selection_cancelled.connect(self.cancel_selection);rlay.addWidget(self.canvas,4)
        statusbar=QHBoxLayout();self.position_label=QLabel('00:00:00.000');self.detection_label=QLabel('Load the demo or your experiment to begin.');self.detection_label.setObjectName('muted');statusbar.addWidget(self.position_label);statusbar.addStretch();statusbar.addWidget(self.detection_label);rlay.addLayout(statusbar)
        self.seekbar=QSlider(Qt.Horizontal);self.seekbar.setRange(0,1000);self.seekbar.sliderReleased.connect(self.seek_from_slider);rlay.addWidget(self.seekbar)
        playback=QHBoxLayout();self.play_button=QPushButton('▶ Play');self.play_button.clicked.connect(self.toggle_play);playback.addWidget(self.play_button)
        self.full_button=QPushButton('Full video');self.full_button.clicked.connect(self.full_video);playback.addWidget(self.full_button)
        self.step_button=QPushButton('Next frame');self.step_button.clicked.connect(self.step_frame);playback.addWidget(self.step_button)
        self.speed=QComboBox();self.speed.addItems(['0.25×','0.5×','1×','2×','4×']);self.speed.setCurrentIndex(2);self.speed.currentIndexChanged.connect(self.change_speed);playback.addWidget(self.speed)
        self.clip_label=QLabel('Click a visit below to review only that interval.');self.clip_label.setObjectName('muted');playback.addWidget(self.clip_label,1);rlay.addLayout(playback)
        self.summary=QLabel('Room totals will appear here.');self.summary.setObjectName('summary');self.summary.setWordWrap(True);rlay.addWidget(self.summary)
        self.table=QTableWidget(0,5);self.table.setHorizontalHeaderLabels(['Visit','Room / status','Start','End','Duration'])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows);self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection);self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(26)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch);self.table.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeToContents)
        self.table.cellClicked.connect(self.visit_clicked);rlay.addWidget(self.table,2)
        footer=QHBoxLayout();self.progress=QProgressBar();self.progress.setRange(0,1000);self.progress.setValue(0);self.progress.setMaximumWidth(220);footer.addWidget(self.progress)
        self.status=QLabel('Ready · fixed overhead camera · one rat');self.status.setWordWrap(True);footer.addWidget(self.status,1);root.addLayout(footer)
        self.edit_controls=[self.draw_button,self.rename_button,self.delete_button,self.load_config_button,self.mode,self.threshold,self.min_area,self.max_area,self.opening,self.bg_button,self.start_input,self.end_input,self.live_time,self.snap_check,self.sample_rat_button,self.sample_floor_button]

    def add_setup_tab(self, panel, title):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 2, 5, 2)
        layout.addWidget(panel)
        layout.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(page)
        self.setup_tabs.addTab(scroll, title)

    def error(self,message):
        self.status.setText(str(message));QMessageBox.warning(self,'CPP Tracker',str(message))

    def busy(self):
        return bool(self.worker and self.worker.isRunning()) or self.recording or self.record_pending

    def refresh_enabled(self,*_):
        if not hasattr(self,'edit_controls'):return
        busy=self.busy() or self.sampling_target is not None;cam=self.camera is not None
        for w in self.edit_controls:w.setEnabled(not busy)
        for w in [self.open_button,self.demo_button,self.session_button]:w.setEnabled(not busy and not cam)
        self.camera_button.setEnabled(not busy)
        self.camera_index.setEnabled(not cam and not busy)
        self.analyze_button.setEnabled(bool(self.path) and not busy and not cam)
        self.record_button.setEnabled(cam and self.frame is not None and not busy)
        self.export_button.setEnabled(bool(self.samples) and not busy)
        self.save_config_button.setEnabled(self.frame is not None and not busy)
        for w in [self.play_button,self.full_button,self.step_button,self.seekbar,self.speed]:w.setEnabled(bool(self.path) and not busy and not cam)
        self.table.setEnabled(not busy and not cam)
        for field in (self.start_time, self.end_time):
            field.setEnabled(self.info is not None and not busy and not cam)
        selected=0<=self.room_list.currentRow()<len(self.zones)
        self.redraw_zone_button.setEnabled(selected and not busy)
        self.snap_zone_button.setEnabled(selected and len(self.zones)>1 and not busy)
        self.undo_zone_button.setEnabled(bool(self.zone_history) and not busy)
        self.mask_check.setEnabled(not busy)
        self.room_list.setEnabled(not busy)
        self.apply_cutoff_button.setEnabled(self.suggested_cutoff is not None and not busy)
        self.stop_button.setEnabled(self.busy())

    def settings(self):
        return TrackingSettings(self.mode.currentData(),self.threshold.value(),self.min_area.value(),self.max_area.value(),self.opening.value(),self.ambiguity_ratio,self.max_gap_s)

    def restore_tracking_controls(self, settings):
        self.ambiguity_ratio = settings.ambiguity_ratio
        self.max_gap_s = settings.max_gap_s
        with ExitStack() as blocked:
            for control in (self.mode, self.threshold, self.min_area, self.max_area, self.opening):
                blocked.enter_context(QSignalBlocker(control))
            self.mode.setCurrentIndex(self.mode.findData(settings.mode))
            self.threshold.setValue(settings.threshold)
            self.min_area.setValue(settings.min_area)
            self.max_area.setValue(settings.max_area)
            self.opening.setValue(settings.opening)
        self.clear_brightness_samples()

    def invalidate_results(self):
        if self.samples:
            self.samples=[];self.visits=[];self.sample_starts=[];self.metadata={};self.table.setRowCount(0)
            self.summary.setText('Setup changed. Analyze again to update the room totals.')
        self.refresh_enabled()

    def tracking_changed(self,*_):
        self.pause()
        mode=self.mode.currentData()
        if mode!=self.last_sample_mode:
            self.rat_intensity=None;self.floor_intensity=None;self.last_sample_mode=mode
            if mode == 'background':
                with QSignalBlocker(self.threshold):
                    self.threshold.setValue(30)
        # Keep min < max while sliding, instead of repeatedly raising errors.
        self.min_area.blockSignals(True);self.max_area.blockSignals(True)
        if self.min_area.value()>=self.max_area.value():
            if self.sender() is self.max_area:self.min_area.setValue(self.max_area.value()-1)
            else:
                self.max_area.setValue(min(10000000,self.min_area.value()+1))
                self.min_area.setValue(min(self.min_area.value(),self.max_area.value()-1))
        self.min_area.blockSignals(False);self.max_area.blockSignals(False)
        self.update_brightness_readout();self.invalidate_results()
        if not self.preview_timer.isActive():
            self.preview_timer.start()

    def clear_results(self):
        self.samples=[];self.visits=[];self.sample_starts=[];self.metadata={};self.table.setRowCount(0)
        self.summary.setText('Room totals will appear here.');self.progress.setValue(0)

    def open_video(self):
        path,_=QFileDialog.getOpenFileName(self,'Import experiment video','','Videos (*.mp4 *.avi *.mov *.mkv *.m4v *.wmv);;All files (*)')
        if path:self.load_video(path)

    def load_video(self,path,keep_setup=False):
        self.cancel_selection(redraw=False)
        self.pause()
        try:
            info=probe(path);t,frame=read_frame(path)
            old_size=(self.frame.shape[1],self.frame.shape[0]) if self.frame is not None else None
            self.path=str(Path(path).resolve());self.info=info;self.frame=frame;self.when=t
            self.zone_history=[];self.clear_brightness_samples()
            if not keep_setup or old_size!=(info.width,info.height):
                self.zones=[];self.background=None;self.background_path=None;self.room_list.clear()
            self.clear_results()
            self.source_label.setText(f'{Path(path).name}\n{info.width} × {info.height} · {timecode(info.duration)}')
            for field in (self.start_time, self.end_time):
                field.set_video_duration(info.duration)
            self.start_input.setText('00:00');self.end_input.setText(timecode(min(1200,info.duration)))
            self.play_start=0;self.play_end=info.duration;self.clip_label.setText('Full video')
            self.status.setText('Draw your room boundaries, then adjust detection until the body center is correct.')
            self.redraw();self.refresh_enabled();return True
        except Exception as e:
            self.error(e);return False

    def open_demo(self):
        path=ROOT/'demo'/'cpp_demo_90s.mp4'
        if not path.exists():
            self.error('Demo missing. Keep the demo folder beside app.py, or generate it with tools/generate_demo.py.');return
        if self.load_video(path):
            self.apply_setup(ROOT/'demo'/'demo_setup.json')
            self.status.setText('Demo ready: 90 seconds, 7 room visits. Click Analyze selected interval.')

    def begin_draw(self):
        if self.frame is None:
            self.error('Import a video or connect a camera first.');return
        self.cancel_selection(redraw=False);self.pause();self.zone_edit_index=None
        self.canvas.begin_selection('zone');self.status.setText('Drag the room rectangle. Green guides show edges snapping to a neighboring room. Escape cancels.')

    def begin_redraw(self):
        i=self.room_list.currentRow()
        if i<0:return
        self.begin_draw();self.zone_edit_index=i;self.canvas.snap_exclude=i
        self.status.setText(f'Redraw {self.zones[i].name}. Its replacement will snap to other rooms; Escape cancels.')

    def snap_toggled(self,checked):
        if hasattr(self,'canvas'):self.canvas.snap_enabled=checked

    def remember_zones(self):
        self.zone_history.append([Zone(**asdict(z)) for z in self.zones])
        self.zone_history=self.zone_history[-30:]

    def add_zone(self,coords):
        index=self.zone_edit_index;self.zone_edit_index=None
        if index is None:
            default=['Striped','Gray'][len(self.zones)] if len(self.zones)<2 else f'Room {len(self.zones)+1}'
            name,ok=QInputDialog.getText(self,'Name this room','Room name:',text=default)
            if not ok:return
        else:name=self.zones[index].name
        try:
            if self.snap_check.isChecked():
                coords,_=snap_rectangle(coords,[z for i,z in enumerate(self.zones) if i!=index],self.canvas.snap_tolerance())
            z=Zone(name.strip(),*coords);h,w=self.frame.shape[:2];z.validate(w,h)
            updated=list(self.zones)
            if index is None:updated.append(z);index=len(updated)-1
            else:updated[index]=z
            if len(updated)>1:validate_zones(updated,w,h)
            self.remember_zones();self.zones=updated;self.update_rooms(index);self.invalidate_results();self.redraw()
            self.status.setText('Room boundaries saved. Analyze again to use these boundaries in the visit intervals.')
        except Exception as e:self.error(e)

    def snap_selected_zone(self):
        i=self.room_list.currentRow()
        if i<0 or len(self.zones)<2:return
        self.cancel_selection(redraw=False);self.pause()
        old=self.zones[i];coords=(old.x1,old.y1,old.x2,old.y2)
        snapped,_=snap_rectangle(coords,[z for j,z in enumerate(self.zones) if i!=j],self.canvas.snap_tolerance())
        if snapped==coords:
            self.status.setText('No nearby edges need snapping. Use Redraw selected and bring its edges within 16 display pixels of the neighboring room.');return
        try:
            updated=list(self.zones);updated[i]=Zone(old.name,*snapped)
            validate_zones(updated,self.frame.shape[1],self.frame.shape[0])
            self.remember_zones();self.zones=updated;self.update_rooms(i);self.invalidate_results();self.redraw()
            self.status.setText('Selected room snapped to the neighboring edges. Analyze again to update the intervals. Undo room change restores the previous boundaries.')
        except Exception as e:self.error(e)

    def undo_zone_change(self):
        if not self.zone_history:return
        self.cancel_selection(redraw=False);self.pause();self.zones=self.zone_history.pop()
        self.update_rooms();self.invalidate_results();self.redraw();self.status.setText('Previous room boundaries restored. Analyze again to update intervals.')

    def update_rooms(self,selected=None):
        if selected is None:selected=self.room_list.currentRow()
        self.room_list.clear()
        for i,z in enumerate(self.zones):
            self.room_list.addItem(z.name)
            self.room_list.item(i).setForeground(QColor(ROOM_INKS[i % len(ROOM_INKS)]))
        if self.zones:self.room_list.setCurrentRow(max(0,min(selected,len(self.zones)-1)))
        self.refresh_enabled()

    def cancel_selection(self,redraw=True):
        self.canvas.cancel_drawing();self.sampling_target=None;self.sampling_frame=None;self.zone_edit_index=None
        self.refresh_enabled()
        if redraw:self.redraw();self.status.setText('Selection cancelled.')

    def clear_brightness_samples(self):
        self.rat_intensity=None;self.floor_intensity=None;self.last_sample_mode=self.mode.currentData()
        self.update_brightness_readout()

    def begin_sample(self,target):
        if self.frame is None:
            self.error('Import a video or connect a camera first.');return
        if self.busy():return
        if self.mode.currentData()=='background' and self.background is None:
            self.error('Load an empty-arena image before sampling changes from that reference.');return
        self.cancel_selection(redraw=False);self.pause();self.preview_timer.stop()
        self.sampling_target=target;self.sampling_frame=self.frame.copy();self.canvas.begin_selection('sample')
        # Display the original frame while selecting; existing outlines/masks are hidden.
        self.canvas.set_frame(self.sampling_frame,[])
        self.detection_label.setText('Original frame · brightness sampling')
        self.status.setText(f'Drag a small patch entirely inside the {"rat’s body" if target=="rat" else "floor"}. The frame is paused. Escape cancels.')
        self.refresh_enabled()

    def finish_sample(self,coords):
        target=self.sampling_target
        if target is None or self.sampling_frame is None:return
        try:
            measurement=measure_intensity(self.sampling_frame,coords,self.mode.currentData(),self.background)
            if target=='rat':self.rat_intensity=measurement
            else:self.floor_intensity=measurement
            self.sampling_target=None;self.sampling_frame=None
            self.update_brightness_readout();self.refresh_enabled();self.redraw()
            self.status.setText(f'{target.capitalize()} sample: median {measurement.median:.1f}, mean {measurement.mean:.1f}, range {measurement.minimum}–{measurement.maximum} ({measurement.pixels} pixels).')
        except Exception as e:self.cancel_selection();self.error(e)

    def update_brightness_readout(self):
        mode=self.mode.currentData();difference=mode=='background'
        self.sample_hint.setText('Samples measure change from the empty arena (0 = unchanged). Drag a patch of rat and a patch of floor.' if difference else 'Drag a small patch inside the rat, then a patch of floor. Brightness: 0 = black, 255 = white.')
        for label,name,sample in [(self.rat_readout,'Rat',self.rat_intensity),(self.floor_readout,'Floor',self.floor_intensity)]:
            if sample is None:label.setText(f'{name}: not sampled');label.setToolTip('');continue
            kind = 'change median' if difference else 'median'
            readout = (f'{name}: {kind} {sample.median:.1f} · mean {sample.mean:.1f}\n'
                       f'Range {sample.minimum}–{sample.maximum} · {sample.pixels:,} pixels')
            if difference:
                readout += f'\nOriginal brightness median {sample.raw_median:.1f}'
            label.setText(readout)
            label.setToolTip(f'Video rectangle {sample.rect}. Middle 80%: {sample.p10:.1f}–{sample.p90:.1f}. Original brightness median: {sample.raw_median:.1f}.')
        self.brightness_scale.set_values(self.rat_intensity,self.floor_intensity,self.threshold.value())
        self.suggested_cutoff=None
        if self.rat_intensity is not None and self.floor_intensity is not None:
            try:
                value,overlap=suggest_threshold(self.rat_intensity,self.floor_intensity,mode)
                self.suggested_cutoff=value
                self.suggestion_label.setText(f'Suggested cutoff: {value}. '+('Sample ranges overlap; inspect the mask carefully.' if overlap else 'Check the mask after applying.'))
            except ValueError as e:self.suggestion_label.setText(str(e))
        else:self.suggestion_label.setText('Sample both areas for a suggested cutoff.')
        self.refresh_enabled()

    def apply_suggested_cutoff(self):
        if self.suggested_cutoff is None:return
        self.threshold.setValue(self.suggested_cutoff)
        self.mask_check.setChecked(True);self.preview_timer.stop();self.redraw()
        self.status.setText('Suggested cutoff applied. The white mask should follow the body. Check several positions in both rooms.')

    def rename_zone(self):
        i=self.room_list.currentRow()
        if i<0:return
        name,ok=QInputDialog.getText(self,'Rename room','Room name:',text=self.zones[i].name)
        if ok:
            old=self.zones[i].name;self.zones[i].name=name.strip()
            try:
                self.zones[i].validate(self.frame.shape[1],self.frame.shape[0])
                if len({z.name for z in self.zones})!=len(self.zones):raise ValueError('Room names must be unique.')
            except Exception as e:self.zones[i].name=old;self.error(e);return
            self.zones[i].name=old;self.remember_zones();self.zones[i].name=name.strip()
            self.update_rooms();self.invalidate_results();self.redraw()

    def delete_zone(self):
        i=self.room_list.currentRow()
        if i>=0:
            self.remember_zones();self.zones.pop(i);self.update_rooms();self.invalidate_results();self.redraw()

    def load_background(self):
        path,_=QFileDialog.getOpenFileName(self,'Empty arena (same camera position, no rat)','','Images (*.png *.jpg *.jpeg *.bmp *.tif)')
        if not path:return
        try:
            bg=read_reference(path, self.frame.shape[:2] if self.frame is not None else None)
            self.background=bg;self.background_path=str(Path(path).resolve())
            self.mode.setCurrentIndex(2);self.clear_brightness_samples();self.invalidate_results();self.redraw()
        except Exception as e:self.error(e)

    def save_setup(self):
        path,_=QFileDialog.getSaveFileName(self,'Save room and tracking setup','cpp_setup.json','JSON (*.json)')
        if not path:return
        try:
            payload={'version':1,'image_size':[self.frame.shape[1],self.frame.shape[0]],'zones':[asdict(z) for z in self.zones],
                     'tracking':asdict(self.settings()),'background_path':self.background_path,
                     'start':self.start_input.text(),'end':self.end_input.text(),'live_duration':self.max_input.text(),'snap_edges':self.snap_check.isChecked()}
            Path(path).write_text(json.dumps(payload,indent=2),encoding='utf-8');self.status.setText('Setup saved.')
        except Exception as e:self.error(e)

    def load_setup(self):
        path,_=QFileDialog.getOpenFileName(self,'Load setup','','JSON (*.json)')
        if path:self.apply_setup(path)

    def apply_setup(self,path):
        try:
            if self.frame is None:raise ValueError('Import the video or connect the camera before loading a setup.')
            data=json.loads(Path(path).read_text(encoding='utf-8'))
            h,w=self.frame.shape[:2]
            if data['image_size']!=[w,h]:raise ValueError('Setup dimensions do not match this video. Draw new room boundaries.')
            zones=[Zone(**z) for z in data['zones']];validate_zones(zones,w,h)
            settings=TrackingSettings(**data['tracking']);settings.validate()
            bg=None;bgpath=None
            if data.get('background_path'):
                bgpath=Path(data['background_path'])
                if not bgpath.is_absolute():bgpath=Path(path).parent/bgpath
                bg=read_reference(bgpath,(h,w))
            self.zones=zones;self.background=bg;self.background_path=str(bgpath) if bgpath else None
            self.restore_tracking_controls(settings)
            self.start_input.setText(data.get('start','00:00'));self.end_input.setText(data.get('end',self.end_input.text()));self.max_input.setText(data.get('live_duration','20:00'))
            self.zone_history=[];self.snap_check.setChecked(data.get('snap_edges',True))
            self.update_rooms();self.invalidate_results();self.redraw();self.status.setText('Setup loaded.')
        except Exception as e:self.error(e)

    def detection_at(self,when):
        i=bisect.bisect_right(self.sample_starts,when+1e-8)-1
        if i>=0 and self.samples[i].start<=when<self.samples[i].end:
            s=self.samples[i]
            return Detection((s.x,s.y) if s.x is not None and s.y is not None else None,s.area,s.reason),s.zone
        return None,None

    def redraw(self,*_):
        if self.frame is None:return
        if self.sampling_target is not None:
            self.canvas.set_frame(self.sampling_frame,[]);return
        detection=None;label=None;frame=self.frame
        try:
            if self.samples and not self.mask_check.isChecked():detection,label=self.detection_at(self.when)
            if detection is None and self.zones:
                detector=Detector(self.settings(),self.zones,frame.shape,self.background)
                detection=detector.detect(frame);label=zone_at(detection.center,self.zones)
                if self.mask_check.isChecked():frame=cv2.cvtColor(detector.last_mask,cv2.COLOR_GRAY2BGR)
            self.canvas.set_frame(frame,self.zones,detection)
            self.detection_label.setText(f'{label} · {detection.reason}' if detection else 'Draw room boundaries to preview tracking.')
        except Exception as e:
            self.canvas.set_frame(frame,self.zones);self.detection_label.setText(str(e))
        self.position_label.setText(timecode(self.when))
        if self.info and not self.seekbar.isSliderDown():self.seekbar.setValue(int(self.when/self.info.duration*1000))

    def run_analysis(self):
        self.cancel_selection(redraw=False);self.preview_timer.stop()
        try:
            validate_zones(self.zones,self.info.width,self.info.height)
            settings=self.settings();settings.validate()
            start=parse_time(self.start_input.text());end=parse_time(self.end_input.text())
            if end<=start:raise ValueError('Video end must be later than video start.')
            if start>=self.info.duration:raise ValueError('Video start must be within the recording.')
            if settings.mode=='background' and self.background is None:
                raise ValueError('Load the empty-arena image on the Detection tab before analyzing again.')
            self.pause();self.clear_results()
            self.worker=AnalysisWorker(self.path,list(self.zones),settings,start,end,self.background)
            self.worker.progress.connect(self.analysis_progress);self.worker.result.connect(self.analysis_done)
            self.worker.error.connect(self.error);self.worker.finished.connect(self.work_finished)
            self.worker.start();self.refresh_enabled();self.status.setText('Analyzing every frame…')
        except Exception as e:self.error(e)

    def analysis_progress(self,p,frame,d,t):
        self.progress.setValue(int(p*1000));self.frame=frame;self.when=t
        self.canvas.set_frame(frame,self.zones,d);self.position_label.setText(timecode(t))
        self.detection_label.setText(f'{zone_at(d.center,self.zones)} · {d.reason}')

    def analysis_done(self,samples,meta):
        if self.settings().mode == 'background':
            meta['background_path'] = self.background_path
        self.samples=samples;self.metadata=meta;self.populate_results()
        if samples:
            self.seek_to(samples[0].start)
            self.play_start=samples[0].start;self.play_end=samples[-1].end
            self.clip_label.setText(f'Analyzed interval: {timecode(self.play_start)} – {timecode(self.play_end)}')
        text='Analysis complete.' if meta.get('completed') else 'Partial analysis saved in memory; export to keep it.'
        self.status.setText(text+' Click a visit to review it. Export saves CSV files and session metadata.')

    def work_finished(self):
        self.refresh_enabled()

    def populate_results(self):
        self.visits=visits_from_samples(self.samples);self.sample_starts=[s.start for s in self.samples]
        self.table.setRowCount(len(self.visits))
        totals={}
        for i,v in enumerate(self.visits):
            totals[v.zone]=totals.get(v.zone,0)+v.duration
            for j,value in enumerate([str(i+1),v.zone,timecode(v.start),timecode(v.end),f'{v.duration:.3f} s']):
                item=QTableWidgetItem(value)
                if v.zone in ('Untracked','Ambiguous'):item.setForeground(QColor('#89400e'))
                self.table.setItem(i,j,item)
        self.update_summary(totals);self.refresh_enabled()

    def update_summary(self,totals):
        labels=[z.name for z in self.zones]+[l for l in ('Outside','Untracked','Ambiguous') if totals.get(l,0)>0]
        total=sum(totals.values())
        parts=[f'{label}: {totals.get(label,0):.2f} s' for label in labels]
        parts.append(f'Total: {total:.2f} s');self.summary.setText('    ·    '.join(parts))

    def export(self):
        directory=QFileDialog.getExistingDirectory(self,'Choose parent folder for a new results folder')
        if not directory:return
        try:
            name='cpp_results_'+time.strftime('%Y%m%d_%H%M%S')
            destination=Path(directory)/name
            n=1
            while destination.exists():destination=Path(directory)/f'{name}_{n}';n+=1
            export_results(destination,self.samples,self.zones,self.metadata)
            self.status.setText('Saved visits.csv, frames.csv, summary.csv and session.json to '+str(destination))
        except Exception as e:self.error(e)

    def open_results(self):
        path,_=QFileDialog.getOpenFileName(self,'Open exported session.json','','JSON (*.json)')
        if not path:return
        try:
            meta=json.loads(Path(path).read_text(encoding='utf-8'))
            video=Path(meta['source_video'])
            if not video.is_absolute():video=Path(path).parent/video
            if not video.exists():
                replacement,_=QFileDialog.getOpenFileName(self,'Locate the original video','','Videos (*.mp4 *.avi *.mov *.mkv);;All files (*)')
                if not replacement:return
                video=Path(replacement)
            zones=[Zone(**z) for z in meta['zones']]
            samples=[]
            with (Path(path).parent/'frames.csv').open(encoding='utf-8-sig',newline='') as f:
                for r in csv.DictReader(f):
                    samples.append(Sample(float(r['start_video_s']),float(r['end_video_s']),float(r['center_x_px']) if r['center_x_px'] else None,float(r['center_y_px']) if r['center_y_px'] else None,r['zone'],float(r['body_area_px2']),r['status']))
            info=probe(video);validate_zones(zones,info.width,info.height)
            settings=TrackingSettings(**meta.get('tracking_settings',{}))
            settings.validate()
            if not self.load_video(video):return
            self.restore_tracking_controls(settings)
            message='Saved results loaded. Click a visit to review it against the original video.'
            if settings.mode == 'background':
                reference = meta.get('background_path')
                if reference:
                    reference = Path(path).parent / reference
                    try:
                        self.background = read_reference(reference, (info.height, info.width))
                        self.background_path = str(reference.resolve())
                    except ValueError:
                        pass  # Previously scored visits can still be replayed.
                if self.background is None:
                    message += ' Load the empty-arena image on the Detection tab to analyze again.'
            self.zones=zones;self.samples=samples;self.metadata={**meta,'source_video':str(video.resolve())}
            self.mask_check.setChecked(False)
            self.update_rooms();self.populate_results()
            if meta.get('completed'):
                self.progress.setValue(self.progress.maximum())
            if samples:
                self.play_start, self.play_end = samples[0].start, samples[-1].end
                for field, seconds in [(self.start_input, self.play_start), (self.end_input, self.play_end)]:
                    formatted = timecode(seconds)
                    field.setText(formatted if abs(parse_time(formatted)-seconds)<1e-9 else str(seconds))
                self.clip_label.setText(f'Analyzed interval · {timecode(self.play_start)} – {timecode(self.play_end)}')
                self.seek_to(self.play_start)
            else:
                self.redraw()
            self.status.setText(message)
        except Exception as e:self.error(e)

    def visit_clicked(self,row,column):
        if row>=len(self.visits) or not self.path:return
        v=self.visits[row];self.pause();self.play_start=v.start;self.play_end=v.end
        self.seek_to(v.start);self.clip_label.setText(f'{v.zone} · {timecode(v.start)} – {timecode(v.end)}')
        self.start_play()

    def pause(self):
        self.player_timer.stop();self.playing=False
        if hasattr(self,'play_button'):self.play_button.setText('▶ Play')
        if self.reader:self.reader.close();self.reader=None
        self.iterator=None;self.next_frame=None

    def seek_to(self,when):
        if not self.path:return
        when=max(0,min(when,self.info.duration-1e-6))
        _,self.frame=read_frame(self.path,when);self.when=when;self.redraw()

    def seek_from_slider(self):
        self.pause();self.play_start=0;self.play_end=self.info.duration
        self.clip_label.setText('Full video');self.seek_to(self.seekbar.value()/1000*self.info.duration)

    def full_video(self):
        self.pause();self.play_start=0;self.play_end=self.info.duration;self.clip_label.setText('Full video');self.seek_to(0)

    def toggle_play(self):
        if self.playing:self.pause()
        else:self.start_play()

    def start_play(self):
        if not self.path:return
        try:
            if self.when>=self.play_end-1e-6 or self.when<self.play_start:self.seek_to(self.play_start)
            self.reader=VideoReader(self.path,self.when);self.iterator=iter(self.reader)
            self.next_frame=next(self.iterator,None)
            while self.next_frame and self.next_frame[0]<=self.when+1e-8:self.next_frame=next(self.iterator,None)
            self.anchor_clock=time.monotonic();self.anchor_video=self.when
            self.playing=True;self.play_button.setText('Ⅱ Pause');self.player_timer.start()
        except Exception as e:self.pause();self.error(e)

    def play_tick(self):
        try:
            rate=[.25,.5,1,2,4][self.speed.currentIndex()]
            target=min(self.play_end,self.anchor_video+(time.monotonic()-self.anchor_clock)*rate)
            changed=False
            while self.next_frame and self.next_frame[0]<=target and self.next_frame[0]<self.play_end-1e-9:
                self.when,self.frame,_=self.next_frame;changed=True;self.next_frame=next(self.iterator,None)
            if changed:self.redraw()
            if target>=self.play_end-1e-6:
                self.pause();self.when=self.play_end;self.position_label.setText(timecode(self.when))
        except Exception as e:self.pause();self.error(e)

    def step_frame(self):
        if not self.path:return
        self.pause();reader=VideoReader(self.path,self.when)
        try:
            for t,frame,_ in reader:
                if t>self.when+1e-7 and t<self.play_end:
                    self.when=t;self.frame=frame;self.redraw();break
        finally:reader.close()

    def change_speed(self):
        if self.playing:self.pause();self.start_play()

    def toggle_camera(self):
        if self.camera:
            self.camera.request_shutdown();self.camera_button.setEnabled(False);self.status.setText('Closing camera…');return
        self.cancel_selection(redraw=False);self.pause();self.clear_results();self.path=None;self.info=None;self.frame=None;self.zones=[];self.zone_history=[];self.background=None;self.background_path=None;self.clear_brightness_samples();self.update_rooms()
        self.camera=CameraWorker(self.camera_index.currentIndex())
        self.camera.frame_ready.connect(self.camera_frame);self.camera.stats.connect(self.camera_stats)
        self.camera.recording_aborted.connect(self.live_aborted);self.camera.recording_started.connect(self.live_started);self.camera.recording_done.connect(self.live_done)
        self.camera.error.connect(self.camera_error);self.camera.finished.connect(self.camera_closed)
        self.camera.start();self.camera_button.setText('Disconnect');self.source_label.setText(f'Camera {self.camera_index.currentIndex()} · connecting…');self.refresh_enabled()

    def camera_frame(self,frame,now):
        if self.sampling_target is not None:return
        self.frame=frame
        if not self.recording:self.when=0;self.redraw()
        else:self.canvas.set_frame(frame,self.zones,getattr(self,'live_detection',None))
        self.source_label.setText(f'Camera {self.camera_index.currentIndex()} · {frame.shape[1]} × {frame.shape[0]}')
        self.refresh_enabled()

    def camera_stats(self,data):
        self.when=data['elapsed'];self.live_detection=data['detection']
        self.position_label.setText(timecode(self.when));self.update_summary(data['totals'])
        self.detection_label.setText(f'{zone_at(self.live_detection.center,self.zones)} · {self.live_detection.reason}')
        self.progress.setValue(int(min(1,self.when/self.live_duration)*1000))

    def start_recording(self):
        self.cancel_selection(redraw=False);self.preview_timer.stop()
        try:
            h,w=self.frame.shape[:2];validate_zones(self.zones,w,h);settings=self.settings();settings.validate()
            Detector(settings,self.zones,self.frame.shape,self.background)
            duration=parse_time(self.max_input.text())
            if duration<=0:raise ValueError('Live duration must be greater than zero.')
            path,_=QFileDialog.getSaveFileName(self,'Save live recording','cpp_recording_'+time.strftime('%Y%m%d_%H%M%S')+'.mp4','MP4 (*.mp4)')
            if not path:return
            if not path.lower().endswith('.mp4'):path+='.mp4'
            # A distinct output avoids replacing existing recordings or their audit files.
            if Path(path).exists() or (Path(path).parent/Path(path).stem).exists():raise ValueError('Choose a new filename to preserve the existing recording and results.')
            self.clear_results();self.live_duration=duration;self.record_pending=True
            self.camera.start_recording(path,list(self.zones),settings,duration,self.background,self.background_path)
            self.status.setText('Starting recording…');self.refresh_enabled()
        except Exception as e:self.error(e)

    def live_aborted(self):
        self.record_pending=False;self.recording=False
        self.status.setText('Recording cancelled before the first frame arrived.')
        self.refresh_enabled()

    def live_started(self):
        self.record_pending=False;self.recording=True;self.refresh_enabled()
        self.status.setText('Recording. Video and occupancy timing use the acquisition clock; capture gaps are flagged.')

    def live_done(self,samples,meta,path):
        self.recording=False;self.record_pending=False
        self.pending_live_results=(samples,meta,path)
        self.status.setText('Recording stopped. Finishing camera preview before opening the saved video…')
        if self.camera:self.camera.request_shutdown()

    def camera_error(self,message):
        self.recording=False;self.record_pending=False;self.error(message)

    def camera_closed(self):
        self.camera=None;self.camera_button.setText('Connect');self.recording=False;self.record_pending=False
        if hasattr(self,'pending_live_results'):
            samples,meta,path=self.pending_live_results;del self.pending_live_results
            zones=self.zones
            if self.load_video(path,keep_setup=True):
                self.zones=zones;self.samples=samples;self.metadata=meta;self.populate_results();self.redraw()
                self.status.setText(f'{meta["stop_reason"]}. Saved video and results: {Path(path).parent/Path(path).stem}')
        else:self.source_label.setText('Camera disconnected. Import a video or reconnect.')
        self.refresh_enabled()

    def stop_work(self):
        if self.worker and self.worker.isRunning():self.worker.cancelled=True;self.status.setText('Stopping analysis; completed intervals will be kept.')
        if self.camera and (self.recording or self.record_pending):self.camera.stop_recording();self.status.setText('Stopping and saving recording…')

    def closeEvent(self,event):
        if self.busy() or self.camera:
            self.stop_work()
            if self.camera:self.camera.request_shutdown()
            event.ignore();self.status.setText('Finishing active work. Close the window again after it stops.');return
        self.pause();event.accept()


def main():
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs, True)
    app=QApplication(sys.argv)
    app.setApplicationName('CPP Tracker')
    window=MainWindow()
    screen = app.primaryScreen()
    if screen is not None:
        available = screen.availableGeometry()
        window.resize(min(1440, available.width() - 24), min(960, available.height() - 48))
    window.show()
    if '--demo' in sys.argv:QTimer.singleShot(200,window.open_demo)
    return app.exec()

if __name__=='__main__':sys.exit(main())
