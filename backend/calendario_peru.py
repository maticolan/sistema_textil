"""Calendario nacional: lunes a sábado, excepto los feriados del D. Leg. 713 art. 6.
Fuente contrastada el 29/11/2026:
https://diariooficial.elperuano.pe/Normas/obtenerDocumento?idNorma=110007
No incluye días compensables del sector público ni feriados regionales.
"""
from datetime import date, timedelta
from functools import lru_cache
from calendar import monthrange

def easter(year):
    a=year%19; b=year//100; c=year%100; d=b//4; e=b%4
    f=(b+8)//25; g=(b-f+1)//3; h=(19*a+b-d-g+15)%30
    i=c//4; k=c%4; l=(32+2*e+2*i-h-k)%7
    m=(a+11*h+22*l)//451; n=h+l-7*m+114
    return date(year,n//31,n%31+1)

@lru_cache(maxsize=256)
def holidays(year):
    fixed={(1,1):'Año Nuevo',(5,1):'Día del Trabajo',(6,7):'Batalla de Arica y Día de la Bandera',
        (6,29):'San Pedro y San Pablo',(7,23):'Día de la Fuerza Aérea del Perú',
        (7,28):'Fiestas Patrias',(7,29):'Fiestas Patrias',(8,6):'Batalla de Junín',
        (8,30):'Santa Rosa de Lima',(10,8):'Combate de Angamos',(11,1):'Todos los Santos',
        (12,8):'Inmaculada Concepción',(12,9):'Batalla de Ayacucho',(12,25):'Navidad'}
    days={date(year,month,day):name for (month,day),name in fixed.items()}
    sunday=easter(year)
    days[sunday-timedelta(days=3)]='Jueves Santo'
    days[sunday-timedelta(days=2)]='Viernes Santo'
    return days

def working(day):
    return day.weekday()!=6 and day not in holidays(day.year)

def next_working(day):
    while not working(day): day+=timedelta(days=1)
    return day

def count_working(start,end):
    return sum(working(start+timedelta(days=i)) for i in range(max(0,(end-start).days+1)))

def summary(year,start=None):
    start=start or date(year,1,1)
    week_end=min(start+timedelta(days=6-start.weekday()),date(year,12,31))
    month_end=date(start.year,start.month,monthrange(start.year,start.month)[1])
    periods={key:dict(inicio=start,fin=end,dias=count_working(start,end))
        for key,end in [('semana',week_end),('mes',month_end),('anio',date(year,12,31))]}
    return dict(anio=year,jornada_horas=8,regla='Lunes a sábado, excepto feriados nacionales del Perú',
        feriados=[dict(fecha=day,nombre=name) for day,name in sorted(holidays(year).items())],
        dias_anuales=count_working(date(year,1,1),date(year,12,31)),periodos=periods,
        fuente='https://diariooficial.elperuano.pe/Normas/obtenerDocumento?idNorma=110007')
