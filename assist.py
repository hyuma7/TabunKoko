"""Local, bounded screenshot-based target assist. Never clicks or saves frames."""
from __future__ import annotations
import math
import queue
import threading
import time


def choose_target(boxes, cursor):
    """Prefer centers of small, approximately rectangular UI controls."""
    candidates = []
    for x, y, w, h, confidence in boxes:
        if not (10 <= w <= 108 and 10 <= h <= 52 and .55 <= w / h <= 7):
            continue
        cx, cy = x + w / 2, y + h / 2
        d = math.hypot(cx - cursor[0], cy - cursor[1])
        if d <= 17:
            candidates.append((d + (1-confidence)*9, (round(cx), round(cy))))
    return min(candidates)[1] if candidates else None


def correction(previous, proposed, target, last=None):
    """A slow approach can snap up to 13 px, once per nearby target."""
    if target is None:
        return proposed
    dx, dy = proposed[0] - previous[0], proposed[1] - previous[1]
    tx, ty = target[0] - proposed[0], target[1] - proposed[1]
    step = math.hypot(dx, dy)
    distance = math.hypot(tx, ty)
    if last is not None and math.hypot(target[0]-last[0], target[1]-last[1]) < 12:
        return proposed
    if 0 < step <= 12 and 2 <= distance <= 13 and dx * tx + dy * ty >= .6 * step * distance:
        return target
    return proposed


class ScreenAssist:
    def __init__(self):
        self.requests=queue.Queue(maxsize=1)
        self.snapshot=None
        self.last_snap=None
        self.last_request=0.0
        self.generation=0
        self.active=False
        self.thread=None

    def clear(self):
        self.generation+=1
        self.snapshot=None
        self.last_snap=None
        self.active=False

    def refine(self, previous, proposed, desktop):
        now=time.monotonic()
        self.active=True
        if self.thread is None or not self.thread.is_alive():
            self.thread=threading.Thread(target=self._run,daemon=True)
            self.thread.start()
        if self.last_snap and math.hypot(previous[0]-self.last_snap[0],previous[1]-self.last_snap[1])>30:
            self.last_snap=None
        if now-self.last_request>.12:
            self.last_request=now
            try:
                self.requests.get_nowait()
            except queue.Empty:
                pass
            self.requests.put_nowait((self.generation,previous,desktop))
        snap=self.snapshot
        if snap and snap[0]==self.generation and now-snap[1]<.30:
            result=correction(previous,proposed,snap[2],self.last_snap)
            if result!=proposed:
                self.last_snap=result
                return result
        return proposed

    def _run(self):
        import cv2
        import numpy as np
        from mss import MSS

        capture = None
        while True:
            gen, cursor, bounds=self.requests.get()
            if not self.active or gen!=self.generation:
                continue
            try:
                left,top,right,bottom=bounds
                x0,y0=max(left,cursor[0]-100),max(top,cursor[1]-80)
                x1,y1=min(right,cursor[0]+100),min(bottom,cursor[1]+80)
                if x1-x0<20 or y1-y0<20:
                    continue
                if capture is None:
                    capture = MSS()
                shot = capture.grab((x0, y0, x1, y1))
                gray = cv2.cvtColor(np.asarray(shot), cv2.COLOR_BGRA2GRAY)
                edges=cv2.Canny(gray,45,115)
                edges=cv2.morphologyEx(edges,cv2.MORPH_CLOSE,np.ones((3,3),np.uint8))
                contours,_=cv2.findContours(edges,cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)
                boxes=[]
                for c in contours:
                    x,y,w,h=cv2.boundingRect(c)
                    if not (10<=w<=108 and 10<=h<=52):
                        continue
                    if x==0 or y==0 or x+w>=gray.shape[1] or y+h>=gray.shape[0]:
                        continue
                    area=cv2.contourArea(c)/max(1,w*h)
                    poly=cv2.approxPolyDP(c,.035*cv2.arcLength(c,True),True)
                    if area<.58 or not 4<=len(poly)<=8:
                        continue
                    boxes.append((x+x0,y+y0,w,h,min(1.,area)))
                best=choose_target(boxes,cursor)
                # Require agreement between consecutive screenshots to avoid
                # snapping to a transient contour (caret, animation, etc.).
                prior=getattr(self,"_prior",None)
                if best and prior and prior[0]==gen and math.hypot(best[0]-prior[1][0],best[1]-prior[1][1])<=5:
                    if self.active and gen==self.generation:
                        self.snapshot=(gen,time.monotonic(),best)
                elif self.active and gen==self.generation:
                    self.snapshot=None
                self._prior=(gen,best) if best else None
            except Exception:
                self.snapshot=None
