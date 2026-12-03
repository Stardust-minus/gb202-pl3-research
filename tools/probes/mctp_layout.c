#include <stdio.h>
#include <stdint.h>
#include <string.h>
typedef uint8_t NvU8; typedef uint32_t NvU32;
#pragma pack(push)
#pragma pack(1)
typedef struct { NvU8 messageType:7; NvU8 ic:1; NvU32 iana; NvU8 instanceId:5; NvU8 rsvd:1; NvU8 d:1; NvU8 rq:1; NvU8 vendorMessageType; NvU8 commandCode; NvU8 messageVersion; } MctpVdmIanaRequest;
typedef struct { MctpVdmIanaRequest request; NvU8 completionCode; } MctpVdmIanaResponse;
typedef struct { NvU32 mctpHeader; MctpVdmIanaRequest request; NvU8 sessionId; } MctpDownloadLogV1;
typedef struct { NvU8 sessionId; NvU8 length; NvU8 data[52]; } MctpVdmIanaDownloadLogResponseV1;
#pragma pack(pop)
#define REF_NUM(reg, val) (((val) & ((1u<<(reg##_XMSB-reg##_XLSB+1))-1)) << reg##_XLSB)
int main(void){
  printf("sizeof req=%zu resp=%zu dl=%zu dlresp=%zu\n", sizeof(MctpVdmIanaRequest), sizeof(MctpVdmIanaResponse), sizeof(MctpDownloadLogV1), sizeof(MctpVdmIanaDownloadLogResponseV1));
  MctpDownloadLogV1 r; memset(&r,0,sizeof r);
  // values from source; use explicit bit positions
  r.mctpHeader = (1u<<31)|(1u<<30)|(1u<<24); // SOM,EOM,TAG=1
  r.request.messageType=0x7f; r.request.ic=0; r.request.iana=0x1647;
  r.request.instanceId=0; r.request.rsvd=0; r.request.d=0; r.request.rq=1;
  r.request.vendorMessageType=1; r.request.commandCode=0x06; r.request.messageVersion=1;
  r.sessionId=0xFF;
  unsigned char *p=(unsigned char*)&r;
  printf("bytes:"); for(size_t i=0;i<sizeof r;i++) printf(" %02x",p[i]); printf("\n");
  printf("dwords:"); for(size_t i=0;i<sizeof r;i+=4){ uint32_t d=0; memcpy(&d,p+i,4); printf(" %08x",d);} printf("\n");
  printf("mctpHeader=%08x rqbyte=%02x\n", r.mctpHeader, p[9]);
  return 0;
}
