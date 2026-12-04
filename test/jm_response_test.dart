import 'package:flutter_test/flutter_test.dart';
import 'package:pica_comic/network/jm_network/jm_response.dart';

void main() {
  group('decodeJmApiResponse', () {
    test('解析正常的 JSON 响应', () {
      var json = decodeJmApiResponse('{"code":200,"data":"abc"}');
      expect(json['code'], 200);
      expect(json['data'], 'abc');
    });

    test('忽略 BOM 和开头的空白字符', () {
      var json = decodeJmApiResponse('\uFEFF  \n{"code":200}');
      expect(json['code'], 200);
      expect(isJmJsonResponse('\uFEFF {"code":200}'), isTrue);
    });

    test('域名失效时返回的 HTML 页面抛出 JmApiResponseException', () {
      const body = '<!-- 108749871353 -->\n'
          '<!DOCTYPE html><html><head><script>'
          'window.location.replace("/")</script></head></html>';
      expect(
        () => decodeJmApiResponse(body),
        throwsA(isA<JmApiResponseException>()),
      );
    });

    test('服务器错误文本抛出 JmApiResponseException', () {
      expect(
        () => decodeJmApiResponse('Could not connect to mysql!'),
        throwsA(isA<JmApiResponseException>()),
      );
    });

    test('空响应抛出 JmApiResponseException', () {
      expect(
        () => decodeJmApiResponse('  \n '),
        throwsA(isA<JmApiResponseException>()),
      );
    });

    test('保留响应片段用于日志', () {
      expect(
        () => decodeJmApiResponse('<!-- 108749871353 -->'),
        throwsA(isA<JmApiResponseException>().having(
          (e) => e.responseSnippet,
          'responseSnippet',
          contains('108749871353'),
        )),
      );
    });
  });

  group('parseJmApiDomains', () {
    test('规范化域名并去重', () {
      expect(
        parseJmApiDomains([
          'https://www.cdnhjk.net/',
          ' WWW.CDNUTC.CC ',
          '',
          'www.cdngwc.net',
          'www.cdngwc.net',
        ]),
        ['www.cdnhjk.net', 'www.cdnutc.cc', 'www.cdngwc.net'],
      );
    });

    test('非列表返回空列表', () {
      expect(parseJmApiDomains(null), isEmpty);
      expect(parseJmApiDomains('www.cdnhjk.net'), isEmpty);
      expect(parseJmApiDomains(<dynamic>[1, null]), isEmpty);
    });

    test('最多保留四个域名', () {
      var domains =
          parseJmApiDomains(['a.com', 'b.com', 'c.com', 'd.com', 'e.com']);
      expect(domains, hasLength(4));
      expect(domains.last, 'd.com');
    });
  });
}
