def masked_input_matches(actual: str, expected: str) -> bool:
    """核对密码字段完整长度及可见字符，兼容 iOS 逐字掩码，不返回凭据。"""

    return len(actual) == len(expected) and all(
        char in "•●*·∙⬤◦" or char == expected[index] for index, char in enumerate(actual)
    )
