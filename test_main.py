import tkinter as tk
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

import main


class ForecastColumnDisplayTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")
        self.addCleanup(self.root.destroy)
        self.root.withdraw()
        self.root.overrideredirect(True)
        self.errors = []
        self.root.report_callback_exception = lambda *args: self.errors.append(args)
        with patch.object(main, "load_history", return_value=[]), \
                patch.object(main, "load_last_model", return_value=None):
            self.app = main.EasyWeatherApp(self.root)
        self.root.minsize(1, 1)
        self.root.geometry("1100x550+20000+20000")
        start = datetime(2026, 12, 2)
        self.hours = [
            {"time": (start + timedelta(hours=i)).isoformat(timespec="minutes"),
             "temp": i}
            for i in range(120)
        ]
        self.app._populate(self.hours)
        self.root.deiconify()
        self.root.update()

    def rendered_text(self):
        return [
            self.app.results.itemcget(item, "text")
            for item in self.app.results.find_all()
            if self.app.results.type(item) == "text"
        ]

    def test_column_colors_headers_and_scrolling(self):
        app = self.app
        self.assertEqual(app.weekday_header.heading("param", "text"), "")
        self.assertEqual(app.weekday_header.heading("t0", "text"), "Wed")
        self.assertEqual(app.tree.heading("t0", "text"), "02 Dec")
        first_row = app.tree.get_children()[0]
        self.assertEqual(app.tree.set(first_row, "t0"), "00:00")

        rectangles = [
            item for item in app.results.find_all()
            if app.results.type(item) == "rectangle"
            and app.results.coords(item)[1] == 0
        ]
        self.assertEqual(
            [app.results.itemcget(item, "fill") for item in rectangles[:5]],
            [main.CELL_BG, main.CELL_BG, main.CELL_ALT_BG,
             main.CELL_BG, main.CELL_ALT_BG])

        app._scroll_table_x("moveto", 0.5)
        self.root.update()
        self.assertAlmostEqual(app.tree.xview()[0],
                               app.weekday_header.xview()[0], places=3)
        first_row = app.tree.get_children()[0]
        for index in range(len(self.hours)):
            cell = app.tree.bbox(first_row, f"t{index}")
            if cell and 0 <= cell[0] - 1 < app.results.winfo_width():
                rectangles = [
                    item for item in app.results.find_all()
                    if app.results.type(item) == "rectangle"
                    and app.results.coords(item)[:2] == [cell[0] - 1, 0]
                ]
                self.assertEqual(len(rectangles), 1)
                expected = main.CELL_BG if index % 2 == 0 else main.CELL_ALT_BG
                self.assertEqual(app.results.itemcget(rectangles[0], "fill"),
                                 expected)
                break
        else:
            self.fail("No forecast cell remained visible after scrolling")
        app.results.event_generate("<MouseWheel>", delta=-120)
        self.root.update()
        self.assertGreater(app.tree.yview()[0], 0)
        self.assertTrue(app.results.winfo_ismapped())

        app._populate(self.hours[:3])
        self.root.update()
        self.assertEqual(len(app.tree.get_children()), len(main.PARAMS))
        self.assertEqual(app.tree.heading("t0", "text"), "02 Dec")
        app._populate([])
        self.root.update()
        self.assertEqual(len(app.tree.get_children()), len(main.PARAMS))
        self.assertFalse(self.errors)

    def test_selection_and_double_click(self):
        app = self.app
        row = app.tree.get_children()[0]
        x, y, width, height = app.tree.bbox(row, "t1")
        x += width // 2 - app.results.winfo_x()
        y += height // 2 - app.results.winfo_y()
        with patch.object(app, "_show_detail") as show_detail:
            for timestamp in (1000, 1050):
                app.results.event_generate(
                    "<ButtonPress-1>", x=x, y=y, rootx=x, rooty=y,
                    time=timestamp)
                app.results.event_generate(
                    "<ButtonRelease-1>", x=x, y=y, rootx=x, rooty=y,
                    time=timestamp + 10)
                self.root.update()
            show_detail.assert_called_once_with(1)
        self.assertIn(row, app.tree.selection())
        self.assertIn(
            main.ACCENT,
            [app.results.itemcget(item, "fill") for item in app.results.find_all()
             if app.results.type(item) == "rectangle"])
        self.assertFalse(self.errors)

    def test_repopulating_same_columns_redraws_results(self):
        updated_hours = [{**hour, "temp": 999} for hour in self.hours]
        self.app._populate(updated_hours)
        self.root.update()

        temp_row = self.app.tree.get_children()[4]
        self.assertEqual(self.app.tree.set(temp_row, "t0"), "999")
        self.assertIn("999", self.rendered_text())
        self.assertFalse(self.errors)

    def test_city_and_model_searches_redraw_results(self):
        app = self.app
        city_hours = [{**hour, "temp": 777} for hour in self.hours]
        model_hours = [{**hour, "temp": 888} for hour in self.hours]
        history_hours = [{**hour, "temp": 555} for hour in self.hours]
        search_hours = [{**hour, "temp": 444} for hour in self.hours]
        app.history = ["City B"]
        with patch.object(main, "_save_state"), \
                patch.object(main, "fetch_forecast", side_effect=[
                    ("City A", city_hours, (0, 0)),
                    ("City A", model_hours, (0, 0)),
                    ("City B", history_hours, (0, 0)),
                    ("City B", search_hours, (0, 0)),
                ]) as fetch:
            app.entry.insert(0, "City A")
            app.entry.focus_force()
            app.entry.event_generate("<Return>")
            self.root.update()
            self.assertIn("777", self.rendered_text())
            self.assertIsNot(self.root.focus_get(), app.tree)

            app.model_var.set("ECMWF IFS 0.25°")
            app.model_cb.event_generate("<<ComboboxSelected>>")
            self.root.update()
            self.assertIn("888", self.rendered_text())
            self.assertNotIn("777", self.rendered_text())
            self.assertEqual(fetch.call_count, 2)
            self.assertEqual(fetch.call_args.kwargs["model"], "ecmwf_ifs025")
            self.assertIsNot(self.root.focus_get(), app.tree)

            history_button = next(
                widget for widget in app.hist_frame.winfo_children()
                if widget.winfo_class() == "TButton" and widget.cget("text") == "City B")
            history_button.invoke()
            self.root.update()
            self.assertIn("555", self.rendered_text())
            self.assertNotIn("888", self.rendered_text())
            self.assertEqual(fetch.call_args.args[0], "City B")

            search_button = next(
                widget for widget in app.entry.master.winfo_children()
                if widget.winfo_class() == "TButton" and widget.cget("text") == "Search")
            search_button.invoke()
            self.root.update()
            self.assertIn("444", self.rendered_text())
            self.assertNotIn("555", self.rendered_text())
            self.assertEqual(fetch.call_count, 4)
            self.assertIsNot(self.root.focus_get(), app.tree)
        self.assertFalse(self.errors)


if __name__ == "__main__":
    unittest.main()
