export SECRET1=a1aLF1uSMK7PzJdzFedAajh70IgLPazmfvraEdI2ha2drxVuXFl3lZ6rlctk21MDg37Wvjnx2io64ElRIJSLUQ
export SECRET2=gX9hvMQHdlpidItMOAdQjSzq09b6C6BmFv3x7OxDdtnLOTjV4ulUdzQCBcAvz8qSqKtyAzrhaCPVhA2LEUTueT

read -rs SECRET && aws ssm put-parameter --region eu-west-2 --name /testarealm/prod/oidc-client-secret --type SecureString \
  --overwrite --value "$SECRET1"; unset SECRET1
read -rs SECRET && aws ssm put-parameter --region eu-west-2 --name /testarealm/prod/oidc-hub-client-secret --type SecureString \
  --overwrite --value "$SECRET2"; unset SECRET2

