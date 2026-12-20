from tests.test_cli_messages import MessagesTestCase

SHA = "0123abc"


class ConsultaTestCase(MessagesTestCase):
    """`grun` pregunta a `gart` («¿cómo funciona X?»): Petición de tipo `consulta`, respondida con texto."""

    def ask(self, *extra, title="How does gart pick a font?"):
        return self.send("--body", "Where is the choice made?", *extra, title=title, type="consulta")

    def accepted_consulta(self, *extra):
        message = self.ask(*extra)["message"]
        self.step("ack", message, self.gart)
        self.step("accept", message, self.gart, "--person")
        return message


class SendConsultaTest(ConsultaTestCase):
    def test_the_event_carries_the_question_scope_and_deadline(self):
        document = self.ask("--path", "src/fonts.rs", "--path", "docs/", "--commit", SHA.upper(),
                            "--deadline", "2027-02-28")
        self.assertEqual(document["status"], "open")
        [event] = self.events()
        self.assertEqual(event["data"], {
            "channel": "request", "to": "acme/gart", "title": "How does gart pick a font?",
            "body": "Where is the choice made?", "request_type": "consulta", "paths": ["src/fonts.rs", "docs"],
            "commit": SHA, "deadline": "2027-02-28"})

    def test_scope_and_deadline_are_optional(self):
        self.ask()
        [event] = self.events()
        self.assertEqual(event["data"]["request_type"], "consulta")
        for key in ("paths", "commit", "deadline", "pieces"):
            self.assertNotIn(key, event["data"])

    def test_show_and_inbox_have_the_type_the_scope_the_deadline(self):
        message = self.ask("--path", "src/a.rs", "--deadline", "2027-02-28")["message"]
        shown = self.validated(self.succeeds("show", message, cwd=self.gart), "gvsd.message/1")
        self.assertEqual((shown["request_type"], shown["paths"], shown["deadline"]),
                         ("consulta", ["src/a.rs"], "2027-02-28"))
        code, out, _ = self.run_cli("show", message, cwd=self.gart)
        self.assertIn("about: src/a.rs", out)
        self.assertIn("answer wanted by: 2027-02-28", out)
        inbox = self.validated(self.succeeds("inbox", cwd=self.gart), "gvsd.inbox/1")
        [item] = inbox["items"]
        self.assertEqual((item["request_type"], item["deadline"], item["action"]), ("consulta", "2027-02-28", "ack"))
        code, out, _ = self.run_cli("inbox", cwd=self.gart)
        self.assertIn("request/consulta", out)
        self.assertIn("(by 2027-02-28)", out)

    def test_options_of_a_consulta_with_another_type_are_usage_errors(self):
        for option, value in (("--path", "src/a.rs"), ("--commit", SHA), ("--deadline", "2027-02-28")):
            message = self.error("usage", "send", "gart", "--type", "contrato", "--title", "T", option, value,
                                 cwd=self.grun)
            self.assertIn(f"{option} goes with --type consulta, not contrato", message)
        self.assertEqual(self.events(), [])

    def test_a_malformed_deadline_is_refused_for_its_reason(self):
        for bad in ("2027-02-30", "28/02/2027", "2027-2-1", "soon"):
            message = self.error("usage", "send", "gart", "--type", "consulta", "--title", "T", "--deadline", bad,
                                 cwd=self.grun)
            self.assertIn("--deadline is a date like 2027-01-31", message)
        self.assert_no_commit()
        self.assertEqual(self.events(), [])

    def test_bad_paths_commit_pieces_and_wait_are_usage_errors(self):
        for args, text in ((("--path", "../x"), "not a path relative"), (("--path", "/etc/passwd"), "not a path relative"),
                           (("--commit", "xyz"), "not a commit id"),
                           (("--commit", "abcd"), "needs at least 7 hex digits"),
                           (("--pieces-file", "p.json"), "goes with --type activo"),
                           (("--wait", "gart@1.0"), "a consulta is one question")):
            message = self.error("usage", "send", "gart", "--type", "consulta", "--title", "T", *args, cwd=self.grun)
            self.assertIn(text, message)
        self.assertEqual(self.events(), [])


class DeliverAnswerTest(ConsultaTestCase):
    def test_the_whole_cycle_with_an_answer_in_the_delivery(self):
        message = self.accepted_consulta("--path", "src/fonts.rs")
        [item] = self.succeeds("inbox", cwd=self.gart)["items"]
        self.assertEqual(item["action"], "deliver")
        answer = "It is chosen in src/fonts.rs by the first match.\nSee also docs/fonts.md."
        delivered = self.step("deliver", message, self.gart, "--answer", answer)
        self.assertEqual(delivered["status"], "delivered")
        last = self.events()[-1]
        self.assertEqual((last["event"], last["data"]), ("deliver", {"delivery": {"answer": answer}}))
        shown = self.validated(self.succeeds("show", message, cwd=self.grun), "gvsd.message/1")
        self.assertEqual((shown["delivery"], shown.get("files")), ({"answer": answer}, None))
        code, out, _ = self.run_cli("show", message, cwd=self.grun)
        self.assertIn("answer:\n  It is chosen in src/fonts.rs by the first match.\n  See also docs/fonts.md.", out)
        [item] = self.succeeds("inbox", cwd=self.grun)["items"]
        self.assertEqual((item["action"], item["request_type"]), ("close", "consulta"))
        self.step("close", message, self.grun)
        self.assertEqual(self.state(message), "closed")
        self.assertEqual(self.result().ignored, [])

    def test_the_answer_can_come_from_a_file(self):
        message = self.accepted_consulta()
        (self.gart / "answer.md").write_text("  Because of X.  \n", encoding="utf-8")
        self.step("deliver", message, self.gart, "--answer-file", "answer.md")
        self.assertEqual(self.events()[-1]["data"]["delivery"], {"answer": "Because of X."})

    def test_answer_excludes_commit_version_file_and_the_file_options(self):
        message = self.accepted_consulta()
        for extra in (("--commit", SHA), ("--version", "0.4"), ("--file", "a.md"), ("--files", "a"),
                      ("--piece", "k=a"), ("--candidate", "k=a"), ("--without", "k")):
            text = self.error("usage", "deliver", message, "--answer", "X", *extra, cwd=self.gart)
            self.assertTrue("not allowed with argument" in text or "does not go with" in text, text)
        self.assertIn("is empty", self.error("usage", "deliver", message, "--answer", "  ", cwd=self.gart))
        self.assertIn("exactly one of", self.error("usage", "deliver", message, cwd=self.gart))
        self.assert_no_commit()

    def test_a_consulta_delivered_with_a_commit_is_refused_for_its_reason(self):
        message = self.accepted_consulta()
        text = self.refused("bad_content", "deliver", message, "--commit", SHA, cwd=self.gart)
        self.assertIn("a consulta is delivered with an answer", text)
        self.refused("bad_content", "deliver", message, "--version", "0.4", cwd=self.gart)

    def test_an_answer_to_a_request_that_is_not_a_consulta_is_refused(self):
        message = self.accepted()
        text = self.refused("bad_content", "deliver", message, "--answer", "text", cwd=self.gart)
        self.assertIn("an answer is only the delivery of a consulta", text)
        self.assertEqual(self.state(message), "accepted")

    def test_an_answer_before_accepting_follows_the_normal_order(self):
        message = self.ask()["message"]
        self.refused("invalid_transition", "deliver", message, "--answer", "text", cwd=self.gart)

    def test_the_answer_is_the_destinations_and_a_return_asks_again(self):
        message = self.accepted_consulta()
        self.refused("wrong_repo", "deliver", message, "--answer", "text", cwd=self.grun)
        self.step("deliver", message, self.gart, "--answer", "first")
        self.step("return", message, self.grun, "--reason", "not what I asked")
        self.step("deliver", message, self.gart, "--answer", "second")
        self.assertEqual(self.succeeds("show", message, cwd=self.grun)["delivery"], {"answer": "second"})
