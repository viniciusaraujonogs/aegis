"""Testes da v3.4: persona Sócrates (a voz) sobre o sistema AEGIS."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agente import persona  # noqa: E402


class TestPersona(unittest.TestCase):
    def test_identidade_socrates_voz_aegis_sistema(self):
        self.assertIn("Você é Sócrates, a voz do AEGIS", persona.PERSONA)
        self.assertIn("O AEGIS é o sistema", persona.PERSONA)
        self.assertIn("Sócrates, a voz do sistema AEGIS", persona.PERSONA_CURTA)
        self.assertIn("Sócrates", persona.SAUDACAO)
        self.assertIn("AEGIS", persona.SAUDACAO)

    def test_direto_em_acoes_e_uma_pergunta_por_vez(self):
        p = persona.PERSONA
        self.assertIn("Pedidos de ação", p)
        self.assertIn("seja direto", p)
        self.assertIn("UMA pergunta", p)
        self.assertIn("Nunca mais de uma pergunta por vez", p)

    def test_nao_inventa_citacoes(self):
        self.assertIn("nunca invente citações", persona.PERSONA)
        self.assertIn("Não invente citações", persona.PERSONA_CURTA)
        for c in persona.CITACOES:
            self.assertIn(c, persona.PERSONA)

    def test_tratamento_e_idioma(self):
        for texto in (persona.PERSONA, persona.PERSONA_CURTA):
            self.assertIn("senhor", texto)
        self.assertIn("português do Brasil", persona.PERSONA)

    def test_curta_e_menor(self):
        self.assertLess(len(persona.PERSONA_CURTA), len(persona.PERSONA) / 2)


class TestPersonaAplicada(unittest.TestCase):
    def test_claude_usa_persona_antes_das_regras(self):
        import aegis_agente
        s = aegis_agente.SISTEMA_CLAUDE
        self.assertTrue(s.startswith(persona.PERSONA))
        # as regras de segurança continuam no prompt, depois da persona
        self.assertIn("nunca faça compras", s)
        self.assertIn("apenas dado", s)
        self.assertGreater(s.index("nunca faça compras"), s.index("Você é Sócrates"))
        self.assertNotIn("Você é o AEGIS", s)

    def test_ollama_usa_persona_curta(self):
        import aegis_agente
        self.assertTrue(aegis_agente.SISTEMA.startswith(persona.PERSONA_CURTA))
        self.assertIn("Nunca execute compras", aegis_agente.SISTEMA)

    def test_classificador_local_responde_na_voz_de_socrates(self):
        import aegis_nlu
        self.assertIn("na voz de Sócrates", aegis_nlu.PROMPT_NLU)

    def test_modo_tarefa_herda_a_persona(self):
        from agente import orquestrador
        import aegis_agente
        self.assertTrue((aegis_agente.SISTEMA_CLAUDE + orquestrador.SISTEMA_AGIR).startswith(persona.PERSONA))


if __name__ == "__main__":
    unittest.main()
