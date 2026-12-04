import 'dart:convert';

/// 禁漫 API 返回非 JSON 数据时抛出的异常.
///
/// 禁漫的 API 域名会不定期更换, 访问失效的域名时服务器不会返回 JSON,
/// 而是返回网页内容 (例如以 `<!-- 108749871353 -->` 或 `<!DOCTYPE html>`
/// 开头的 HTML, 以及 `Restricted Access!` 之类的文本).
/// 直接调用 [jsonDecode] 只会抛出 "Unexpected character" 的 [FormatException],
/// 对用户和日志都没有意义, 因此统一转换为本异常.
class JmApiResponseException implements Exception {
  /// 可以直接展示给用户的错误信息
  final String message;

  /// 响应体片段, 仅用于日志定位
  final String? responseSnippet;

  const JmApiResponseException(this.message, {this.responseSnippet});

  /// 响应体不是有效的 JSON, 通常是 API 域名已失效
  const JmApiResponseException.invalidResponse({this.responseSnippet})
      : message = 'Invalid response from JM API. '
            'The API domain may have expired; '
            'please update the API domains in settings.';

  @override
  String toString() => message;
}

/// 日志中保留的响应体最大长度
const _maxSnippetLength = 200;

/// 去掉响应体开头的 BOM 和空白字符
String trimJmResponse(String body) {
  var text = body;
  if (text.startsWith('\uFEFF')) {
    text = text.substring(1);
  }
  return text.trimLeft();
}

/// 响应体是否是一个 JSON 对象
bool isJmJsonResponse(String body) => trimJmResponse(body).startsWith('{');

/// 截取响应体片段, 用于日志
String jmResponseSnippet(String body) {
  final text = body.replaceAll(RegExp(r'\s+'), ' ').trim();
  if (text.length <= _maxSnippetLength) {
    return text;
  }
  return '${text.substring(0, _maxSnippetLength)}...';
}

/// 解析禁漫 API 返回的 JSON 对象
///
/// 若响应体为空、不是 JSON, 或者不是 JSON 对象 (例如失效域名返回的 HTML
/// 页面), 抛出 [JmApiResponseException].
Map<String, dynamic> decodeJmApiResponse(String body) {
  final text = trimJmResponse(body);
  if (text.isEmpty) {
    throw const JmApiResponseException('Empty data');
  }
  if (!text.startsWith('{')) {
    throw JmApiResponseException.invalidResponse(
        responseSnippet: jmResponseSnippet(text));
  }
  dynamic json;
  try {
    json = jsonDecode(text);
  } on FormatException {
    throw JmApiResponseException.invalidResponse(
        responseSnippet: jmResponseSnippet(text));
  }
  if (json is Map<String, dynamic>) {
    return json;
  }
  throw JmApiResponseException.invalidResponse(
      responseSnippet: jmResponseSnippet(text));
}

/// 禁漫 API 的分流数量
const jmApiDomainCount = 4;

/// 解析并规范化域名服务器返回的域名列表
///
/// 会去掉协议前缀和末尾的斜杠, 过滤空域名与重复域名, 最多保留
/// [jmApiDomainCount] 个域名.
List<String> parseJmApiDomains(dynamic value) {
  if (value is! List) {
    return [];
  }
  var domains = <String>[];
  for (var item in value) {
    if (item is! String) {
      continue;
    }
    var domain = item.trim().toLowerCase();
    if (domain.startsWith('https://')) {
      domain = domain.substring('https://'.length);
    } else if (domain.startsWith('http://')) {
      domain = domain.substring('http://'.length);
    }
    while (domain.endsWith('/')) {
      domain = domain.substring(0, domain.length - 1);
    }
    if (domain.isEmpty || domain.contains('/') || domains.contains(domain)) {
      continue;
    }
    domains.add(domain);
    if (domains.length == jmApiDomainCount) {
      break;
    }
  }
  return domains;
}
