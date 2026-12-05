"""Fechas de referencia y exclusión sin duplicar feriados que caen en domingo."""
import unittest
from datetime import date
from calendario_peru import holidays,working,next_working,count_working,summary


class CalendarPeru(unittest.TestCase):
    def test_easter_changes_each_year(self):
        for year,thursday,friday in [(2026,date(2026,4,2),date(2026,4,3)),(2027,date(2027,3,25),date(2027,3,26))]:
            self.assertEqual(len(holidays(year)),16)
            self.assertEqual(holidays(year)[thursday],'Jueves Santo')
            self.assertEqual(holidays(year)[friday],'Viernes Santo')

    def test_saturday_is_working_and_sunday_is_not(self):
        self.assertTrue(working(date(2026,4,4)))
        self.assertFalse(working(date(2026,4,5)))
        self.assertEqual(next_working(date(2026,4,2)),date(2026,4,4))
        self.assertFalse(working(date(2026,6,7)))
        self.assertEqual(count_working(date(2026,6,1),date(2026,6,7)),6)

    def test_year_and_period_counts(self):
        # 365 días, 52 domingos y 13 feriados que no caen en domingo.
        calendar=summary(2026,date(2026,4,1))
        self.assertEqual(calendar['dias_anuales'],300)
        self.assertEqual(calendar['periodos']['semana']['dias'],2)
        self.assertEqual(calendar['periodos']['mes']['dias'],24)
        self.assertEqual(calendar['periodos']['anio']['fin'],date(2026,12,31))

    def test_campaign_start_in_previous_year_keeps_real_month(self):
        calendar=summary(2027,date(2026,12,15))
        self.assertEqual(calendar['periodos']['mes']['fin'],date(2026,12,31))
        self.assertEqual(calendar['periodos']['semana']['fin'],date(2026,12,20))
        self.assertEqual(calendar['periodos']['anio']['fin'],date(2027,12,31))
        self.assertEqual(calendar['periodos']['mes']['dias'],count_working(date(2026,12,15),date(2026,12,31)))


if __name__=='__main__':unittest.main()
