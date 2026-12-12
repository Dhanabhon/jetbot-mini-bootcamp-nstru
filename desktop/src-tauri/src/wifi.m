#import <CoreWLAN/CoreWLAN.h>
#import <Foundation/Foundation.h>
#import <CoreLocation/CoreLocation.h>

// Caller releases the returned list with studio_free.
char *studio_scan(void) {
    @autoreleasepool {
        static CLLocationManager *manager;
        dispatch_sync(dispatch_get_main_queue(), ^{
            if (!manager) manager = [[CLLocationManager alloc] init];
            if (@available(macOS 11.0, *)) {
                if (manager.authorizationStatus == kCLAuthorizationStatusNotDetermined)
                    [manager requestWhenInUseAuthorization];
            }
        });
        CWInterface *wifi = [CWWiFiClient sharedWiFiClient].interface;
        NSError *error = nil;
        NSSet *networks = [wifi scanForNetworksWithName:nil error:&error];
        if (!networks || error) return NULL;
        NSMutableArray *names = [NSMutableArray array];
        for (CWNetwork *net in networks) {
            NSString *ssid = net.ssid;
            if ([ssid hasPrefix:@"JETBOT-"] && ![ssid containsString:@"\n"])
                [names addObject:ssid];
        }
        return strdup([[names componentsJoinedByString:@"\n"] UTF8String]);
    }
}
void studio_free(char *ptr) { free(ptr); }

// Only request a network already present in the user's preferred networks.
bool studio_join(const char *name) {
    @autoreleasepool {
        NSString *device = [CWWiFiClient sharedWiFiClient].interface.interfaceName;
        if (!device) return false;
        NSString *ssid = [NSString stringWithUTF8String:name];
        NSTask *list = [[NSTask alloc] init];
        list.launchPath = @"/usr/sbin/networksetup";
        list.arguments = @[@"-listpreferredwirelessnetworks",device];
        NSPipe *pipe = [NSPipe pipe];
        list.standardOutput = pipe;
        if (![list launchAndReturnError:nil]) return false;
        NSString *saved = [[NSString alloc] initWithData:[pipe.fileHandleForReading readDataToEndOfFile] encoding:NSUTF8StringEncoding];
        [list waitUntilExit];
        for (NSString *line in [saved componentsSeparatedByString:@"\n"]) {
            if (![[line stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceCharacterSet] isEqualToString:ssid]) continue;
            NSTask *join = [[NSTask alloc] init];
            join.launchPath = list.launchPath;
            join.arguments = @[@"-setairportnetwork",device,ssid];
            if (![join launchAndReturnError:nil]) return false;
            [join waitUntilExit];
            return join.terminationStatus == 0;
        }
        return false;
    }
}
