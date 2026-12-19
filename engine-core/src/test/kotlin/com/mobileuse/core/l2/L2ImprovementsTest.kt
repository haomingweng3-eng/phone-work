package com.mobileuse.core.l2

import java.time.ZonedDateTime
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

class L2ImprovementsTest {

    @Test
    fun `actions parse set_alarm and optional memo across apps`() {
        val a1 = Actions.parseAction("""{"action": "set_alarm", "hour": "8", "minute": "0", "label": "大数据管理与分析"}""")
        assertEquals("set_alarm", a1["action"])
        assertEquals(8, a1["hour"])
        assertEquals(0, a1["minute"])
        assertEquals("大数据管理与分析", a1["label"])

        val a2 = Actions.parseAction("""{"action": "open_app", "app": "时钟", "memo": "12/17 08:00-09:50 大数据管理与分析"}""")
        assertEquals("open_app", a2["action"])
        assertEquals("12/17 08:00-09:50 大数据管理与分析", a2["memo"])
    }

    @Test
    fun `verify prompt requires reason before ok verdict`() {
        val msgs = Prompts.buildVerify(
            goal = "去i山大看看明天的课",
            history = listOf(mapOf("action" to "open_app", "app" to "i山大") to "打开了 i山大（记录：第16周 12/20 无课）"),
            jpeg = null,
            message = "明天没有课",
            now = ZonedDateTime.parse("2026-12-19T15:30:00+08:00"),
        )
        val txt = msgs.single().text
        val reasonIdx = txt.indexOf("\"reason\":")
        val okIdx = txt.indexOf("\"ok\":")
        assertTrue(reasonIdx in 0 until okIdx, "reason field must come before ok verdict in verify prompt")
    }
}
