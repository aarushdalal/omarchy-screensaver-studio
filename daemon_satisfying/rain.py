"""Deterministic fixed-step droplets with volume-conserving collision merges."""
import math
import numpy as np
from .scenes import Geometry
class Rain:
 def __init__(self,seed=1,params=None,palette=None):
  self.rng=np.random.default_rng(seed);self.p=params or {};self.palette=palette or {};self.drops=[];self.clock=0.;self.trails=[]
  for _ in range(36):
   x=float(self.rng.uniform(-1.,1.));y=float(self.rng.uniform(-.7,.9));r=float(self.rng.uniform(.010,.024))
   v=float(self.rng.uniform(.04,.16))
   self.drops.append([x,y,r,v])
   self.trails.append([x,y+v*.65,y,r*.45,float(self.rng.uniform(.2,2.5))])
 def update_theme(self,palette):
  self.palette=palette or {}
 def update(self,dt,time):
  self.clock+=dt;interval=.16/float(self.p.get('rain_intensity',1.))
  while self.clock>interval:
   self.clock-=interval
   if len(self.drops)<180:self.drops.append([float(self.rng.uniform(-1.,1.)),float(self.rng.uniform(-.1,.9)),float(self.rng.uniform(.010,.024)),0.])
  for drop in self.drops:
   x,y,r,v=drop;friction=float(self.p.get('surface_friction',.5))
   acceleration=max(0.,r-.008*friction)*2.2;drop[3]=min(.28,v+acceleration*dt)
   drop[1]-=drop[3]*dt
   if drop[3]>.012:self.trails.append([x,y,drop[1],r*.45,0.])
  # Spatially local collision, exact area conservation in the glass-plane model.
  grid={};removed=set()
  for i,drop in enumerate(self.drops):
   x,y,r,v=drop;cell=(math.floor(x/.06),math.floor(y/.06))
   for dx in [-1,0,1]:
    for dy in [-1,0,1]:
     for j in grid.get((cell[0]+dx,cell[1]+dy),[]):
      if j in removed:continue
      other=self.drops[j];dist=math.hypot(x-other[0],y-other[1])
      if dist<r+other[2]:
       area=r*r+other[2]**2;drop[0]=(x*r*r+other[0]*other[2]**2)/area;drop[1]=(y*r*r+other[1]*other[2]**2)/area;drop[2]=math.sqrt(area);drop[3]=max(v,other[3]);removed.add(j)
       x,y,r,v=drop
   grid.setdefault(cell,[]).append(i)
  self.drops=[d for i,d in enumerate(self.drops) if i not in removed and d[1]>-.95]
  for trail in self.trails:trail[-1]+=dt
  self.trails=[v for v in self.trails if v[-1]<8][-1200:]
 def geometry(self,time):
  g=Geometry();fade=min(time/1.0,1)
  accent=np.array(self.palette.get('accent',(.59,.45,.48)))
  secondary=np.array(self.palette.get('secondary',(.79,.61,.61)))
  for x,a,b,r,age in self.trails:
   g.line([[x,a],[x,b]],accent*1.15*math.exp(-age*.40)*fade,max(1.1,r*190))
  for x,y,r,v in self.drops:
   g.disk(x,y,r,tuple(accent*.55*fade));a=np.linspace(.25,2.4,16)
   g.line(np.column_stack((x+r*.72*np.cos(a),y+r*(1+v*1.5)*np.sin(a))),secondary*1.7*fade,1.35)
   g.circle(x,y,r,tuple(secondary*1.2*fade),1.3,24)
  return g
