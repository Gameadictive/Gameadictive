from __future__ import annotations

import sys
from pathlib import Path


def replace_once(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"Expected exactly one match in {path}, found {count}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def apply(repo: Path) -> None:
    types_h = repo / "src" / "Types.h"
    file_utils = repo / "src" / "FileUtils.cpp"
    types_utils = repo / "src" / "TypesUtils.cpp"
    rotation = repo / "src" / "Rotation.cpp"
    rotation_render = repo / "src" / "RotationRender.cpp"

    replace_once(
        types_h,
        """struct KeybindInfo\n{\n    std::string action_name;\n    Keys button = Keys::NONE;\n""",
        """struct KeybindInfo\n{\n    std::string action_name;\n    int action_id = -1;\n    Keys button = Keys::NONE;\n""",
    )

    replace_once(
        file_utils,
        """std::map<std::string, KeybindInfo> parse_xml_keybinds(const std::filesystem::path &xml_path)\n""",
        """int get_keybind_action_id_from_xml_line(const std::string &line)\n{\n    auto id_start = line.find(\" id=\\\"\");\n    if (id_start == std::string::npos)\n        return -1;\n\n    id_start += std::string{\" id=\\\"\"}.size();\n    const auto id_end = line.find(\"\\\"\", id_start);\n    if (id_end == std::string::npos)\n        return -1;\n\n    try\n    {\n        return std::stoi(line.substr(id_start, id_end - id_start));\n    }\n    catch (...)\n    {\n        return -1;\n    }\n}\n\nstd::map<std::string, KeybindInfo> parse_xml_keybinds(const std::filesystem::path &xml_path)\n""",
    )

    replace_once(
        file_utils,
        """                keybind.action_name = get_keybind_action_name_from_xml_line(line);\n\n                auto button2_start = line.find(\"button2=\\\"\");\n""",
        """                keybind.action_name = get_keybind_action_name_from_xml_line(line);\n                keybind.action_id = get_keybind_action_id_from_xml_line(line);\n\n                auto button2_start = line.find(\"button2=\\\"\");\n""",
    )

    replace_once(
        types_utils,
        """    case WindowsKeys::LeftCtrl:\n        return Keys::LEFT_CTRL;\n    case WindowsKeys::LeftShift:\n        return Keys::LEFT_SHIFT;\n    case WindowsKeys::LeftMenu:\n        return Keys::LEFT_ALT;\n""",
        """    case WindowsKeys::Control:\n    case WindowsKeys::LeftCtrl:\n    case WindowsKeys::RightCtrl:\n        return Keys::LEFT_CTRL;\n    case WindowsKeys::Shift:\n    case WindowsKeys::LeftShift:\n    case WindowsKeys::RightShift:\n        return Keys::LEFT_SHIFT;\n    case WindowsKeys::Alt:\n    case WindowsKeys::LeftMenu:\n    case WindowsKeys::RightMenu:\n        return Keys::LEFT_ALT;\n""",
    )

    replace_once(
        rotation,
        """namespace\n{\nbool IsSkillAutoAttack""",
        """namespace\n{\nconstexpr int DODGE_ACTION_ID = 6;\nstatic auto s_last_dodge_keypress = std::chrono::steady_clock::time_point{};\nstatic SkillID s_last_dodge_skill_id = SkillID::NONE;\n\nbool IsDodgeRotationStep(const RotationStep &step)\n{\n    return step.skill_data.name == \"Death Drop\" || step.skill_data.name == \"Dodge\";\n}\n\nbool IsKeyPressed(const Keys expected_key, const std::vector<uint32_t> &pressed_keys)\n{\n    return std::any_of(pressed_keys.begin(), pressed_keys.end(), [expected_key](const uint32_t raw_key) {\n        const auto windows_key = static_cast<WindowsKeys>(raw_key);\n        return windows_key_to_keys_enum(windows_key) == expected_key;\n    });\n}\n\nbool IsModifierPressed(const Modifiers modifier, const std::vector<uint32_t> &pressed_keys)\n{\n    switch (modifier)\n    {\n    case Modifiers::NONE:\n        return true;\n    case Modifiers::SHIFT:\n        return IsKeyPressed(Keys::LEFT_SHIFT, pressed_keys);\n    case Modifiers::CTRL:\n    case Modifiers::RCTRL:\n        return IsKeyPressed(Keys::LEFT_CTRL, pressed_keys);\n    case Modifiers::ALT:\n    case Modifiers::RALT:\n        return IsKeyPressed(Keys::LEFT_ALT, pressed_keys);\n    default:\n        return false;\n    }\n}\n\nbool IsKeyboardBindingPressed(const KeybindInfo &binding, const std::vector<uint32_t> &pressed_keys)\n{\n    return binding.device == Device::KEYBOARD && IsKeyPressed(binding.button, pressed_keys) &&\n           IsModifierPressed(binding.modifier, pressed_keys);\n}\n\nconst KeybindInfo *FindKeybindByActionID(const std::map<std::string, KeybindInfo> &keybinds, const int action_id)\n{\n    for (const auto &[action_name, binding] : keybinds)\n    {\n        (void)action_name;\n        if (binding.action_id == action_id)\n            return &binding;\n    }\n\n    return nullptr;\n}\n\nbool IsSkillAutoAttack""",
    )

    replace_once(
        rotation,
        """void KeypressSkillDetectionLogic(RotationLogType &rotation_run)\n{\n    static auto timers = SkillDetectionTimers{};\n\n    if (!Settings::UseSkillEvents)\n        return;\n\n    auto &currentKeys = Globals::CurrentlyPressedKeys;\n    if (currentKeys.empty())\n        return;\n""",
        """void KeypressSkillDetectionLogic(RotationLogType &rotation_run)\n{\n    static auto timers = SkillDetectionTimers{};\n\n    auto &currentKeys = Globals::CurrentlyPressedKeys;\n    if (currentKeys.empty())\n        return;\n\n    // Death Drop is the Vindicator dodge. ArcDPS does not always forward its\n    // activation reliably, so consume this rotation step from the actual dodge\n    // keypress. The XML action id (6) is language independent.\n    if (!rotation_run.missing_rotation_steps.empty())\n    {\n        const auto &current_step = rotation_run.missing_rotation_steps.front();\n        if (IsDodgeRotationStep(current_step))\n        {\n            const auto *dodge_binding = FindKeybindByActionID(Globals::RenderData.keybinds, DODGE_ACTION_ID);\n            const auto dodge_pressed = dodge_binding != nullptr\n                                           ? IsKeyboardBindingPressed(*dodge_binding, currentKeys)\n                                           : IsKeyPressed(Keys::V, currentKeys);\n\n            if (dodge_pressed)\n            {\n                s_last_dodge_skill_id = current_step.skill_data.skill_id;\n                s_last_dodge_keypress = std::chrono::steady_clock::now();\n                rotation_run.missing_rotation_steps.pop_front();\n                timers.time_of_last_pop = s_last_dodge_keypress;\n                currentKeys.clear();\n\n                (void)Globals::APIDefs->Log(LOGL_INFO,\n                                            \"GW2RotaHelper\",\n                                            \"Matched Vindicator Death Drop from dodge keybind.\");\n                return;\n            }\n        }\n    }\n\n    if (!Settings::UseSkillEvents)\n        return;\n""",
    )

    replace_once(
        rotation,
        """    const auto duration_since_last_match = GetTimeSinceInSeconds(time_since_last_match);\n    const auto curr_casted_is_auto_attack = IsSkillAutoAttack(current_casted_skill.SkillID,\n""",
        """    const auto duration_since_last_match = GetTimeSinceInSeconds(time_since_last_match);\n\n    // The ArcDPS event may arrive shortly after the keypress already advanced\n    // Death Drop. Ignore that single late event so it cannot desynchronise the\n    // following weapon/legend skill.\n    if (s_last_dodge_skill_id != SkillID::NONE && current_casted_skill.SkillID == s_last_dodge_skill_id &&\n        GetTimeSinceInSeconds(s_last_dodge_keypress) < 2.0f)\n    {\n        s_last_dodge_skill_id = SkillID::NONE;\n        return;\n    }\n\n    const auto curr_casted_is_auto_attack = IsSkillAutoAttack(current_casted_skill.SkillID,\n""",
    )

    replace_once(
        rotation_render,
        """auto DODGE_ICON_ID = 2;\nauto UNK_SKILL_ICON_ID = 0;\n""",
        """auto DODGE_ICON_ID = 2;\nauto UNK_SKILL_ICON_ID = 0;\nconstexpr int DODGE_ACTION_ID = 6;\n""",
    )

    replace_once(
        rotation_render,
        """void DrawKeybind(const std::string &keybind_str)\n""",
        """std::string GetDodgeKeybindString()\n{\n    for (const auto &[action_name, binding] : Globals::RenderData.keybinds)\n    {\n        (void)action_name;\n        if (binding.action_id != DODGE_ACTION_ID)\n            continue;\n\n        auto keybind_str = custom_keys_to_string(binding.button);\n        const auto modifier_str = modifiers_to_string(binding.modifier);\n        if (!modifier_str.empty())\n            keybind_str = modifier_str + \" + \" + keybind_str;\n\n        return keybind_str;\n    }\n\n    return \"V\";\n}\n\nbool IsDodgeRotationStep(const RotationStep &rotation_step)\n{\n    return rotation_step.skill_data.name == \"Death Drop\" || rotation_step.skill_data.name == \"Dodge\";\n}\n\nvoid DrawKeybind(const std::string &keybind_str)\n""",
    )

    replace_once(
        rotation_render,
        """    auto keybind_str = std::string{};\n    if (Settings::XmlSettingsPath.empty())\n""",
        """    if (IsDodgeRotationStep(rotation_step))\n    {\n        DrawKeybind(GetDodgeKeybindString());\n        return;\n    }\n\n    auto keybind_str = std::string{};\n    if (Settings::XmlSettingsPath.empty())\n""",
    )

    print("Applied Vindicator Death Drop keybind/detection fix.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: apply_deathdrop_fix.py <GW2_RotaHelper repository>")
    apply(Path(sys.argv[1]).resolve())
